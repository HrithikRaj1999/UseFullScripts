#!/usr/bin/env python3
from __future__ import annotations

import concurrent.futures
import hashlib
import json
import os
import sys
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path

try:
    import pefile
except Exception as exc:  # pragma: no cover
    print(f"[!] Missing dependency pefile: {exc}")
    print("Install: python -m pip install pefile capstone")
    sys.exit(1)

try:
    from capstone import CS_ARCH_X86, CS_MODE_32, CS_MODE_64, Cs
except Exception as exc:  # pragma: no cover
    print(f"[!] Missing dependency capstone: {exc}")
    print("Install: python -m pip install pefile capstone")
    sys.exit(1)

IMAGE_SCN_MEM_EXECUTE = 0x20000000
MAX_X86_INSN = 15


@dataclass
class SectionInfo:
    name: str
    rva: int
    raw_size: int
    virtual_size: int
    entropy: float
    executable: bool


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def machine_to_mode(machine: int) -> int:
    if machine == 0x8664:
        return CS_MODE_64
    if machine == 0x14C:
        return CS_MODE_32
    raise RuntimeError(f"Unsupported PE machine type: 0x{machine:04X}")


def build_disassembler(mode: int, skipdata: bool) -> Cs:
    md = Cs(CS_ARCH_X86, mode)
    md.detail = False
    md.skipdata = skipdata
    return md


def disasm_filtered(
    mode: int,
    code: bytes,
    decode_start_va: int,
    emit_start_va: int,
    emit_end_va: int,
    skipdata: bool,
) -> tuple[list[str], float]:
    if not code:
        return (['<no disassembly>'], 0.0)
    md = build_disassembler(mode, skipdata)
    lines: list[str] = []
    last_end = decode_start_va
    for ins in md.disasm(code, decode_start_va):
        end_va = ins.address + ins.size
        if end_va > last_end:
            last_end = end_va
        if emit_start_va <= ins.address < emit_end_va:
            lines.append(f"0x{ins.address:016X}: {ins.mnemonic:8} {ins.op_str}")
    coverage = max(0.0, min(1.0, (last_end - decode_start_va) / max(1, len(code))))
    return (lines or ['<no disassembly>'], coverage)


def disasm_auto(
    mode: int,
    code: bytes,
    decode_start_va: int,
    emit_start_va: int,
    emit_end_va: int,
) -> tuple[list[str], str]:
    strict_lines, strict_cov = disasm_filtered(
        mode, code, decode_start_va, emit_start_va, emit_end_va, skipdata=False
    )
    if strict_cov < 0.60 and len(code) >= 64:
        skip_lines, skip_cov = disasm_filtered(
            mode, code, decode_start_va, emit_start_va, emit_end_va, skipdata=True
        )
        if skip_cov > strict_cov + 0.10:
            return skip_lines, 'auto->skipdata'
    return strict_lines, 'auto->strict'


def worker_disasm_chunk(
    idx: int,
    mode: int,
    decode_start_va: int,
    code: bytes,
    emit_start_va: int,
    emit_end_va: int,
) -> tuple[int, list[str], str, str | None]:
    try:
        lines, mode_used = disasm_auto(
            mode, code, decode_start_va, emit_start_va, emit_end_va
        )
        return idx, lines, mode_used, None
    except Exception as exc:
        return idx, [f'; <worker error: {exc}>'], 'error', str(exc)


def align_down(value: int, unit: int) -> int:
    return (value // unit) * unit


def compute_chunk_size(total_exec_size: int, jobs: int) -> int:
    target_chunks = max(1, jobs * 4)
    raw = max(0x1000, total_exec_size // target_chunks)
    return max(0x1000, align_down(raw, 0x1000))


def decode_name(raw: bytes) -> str:
    return raw.rstrip(b'\x00').decode(errors='ignore')


def write_full_text_parallel(pe: pefile.PE, mode: int, out_path: Path, jobs: int) -> dict:
    base = pe.OPTIONAL_HEADER.ImageBase
    exec_sections: list[tuple[str, int, bytes]] = []
    for sec in pe.sections:
        if sec.Characteristics & IMAGE_SCN_MEM_EXECUTE:
            exec_sections.append((decode_name(sec.Name), int(sec.VirtualAddress), sec.get_data()))
    exec_sections.sort(key=lambda x: x[1])

    if not exec_sections:
        out_path.write_text('<no executable sections>\n', encoding='utf-8')
        return {
            'chunks': 0,
            'instruction_lines': 0,
            'errors': 0,
            'auto_skipdata_chunks': 0,
            'chunk_size': 0,
            'chunk_overlap': MAX_X86_INSN * 2,
        }

    total_exec = sum(len(s[2]) for s in exec_sections)
    chunk_size = compute_chunk_size(total_exec, jobs)
    chunk_overlap = MAX_X86_INSN * 2

    descs = []
    idx = 0
    for sec_idx, (sec_name, sec_rva, sec_data) in enumerate(exec_sections):
        sec_len = len(sec_data)
        for target_start in range(0, sec_len, chunk_size):
            target_end = min(sec_len, target_start + chunk_size)
            decode_start = max(0, target_start - chunk_overlap)
            decode_end = min(sec_len, target_end + chunk_overlap)
            descs.append((idx, sec_idx, sec_name, sec_rva, target_start, target_end, decode_start, decode_end))
            idx += 1

    pending: dict[int, tuple[list[str], str, str | None]] = {}
    next_write = 0
    submit_idx = 0
    max_inflight = max(1, jobs * 2)
    insn_count = 0
    errors = 0
    auto_skip = 0

    with out_path.open('w', encoding='utf-8') as out:

        def write_ready() -> None:
            nonlocal next_write, insn_count, errors, auto_skip
            while next_write in pending:
                lines, mode_used, err = pending.pop(next_write)
                d = descs[next_write]
                _, _, sec_name, sec_rva, t0, t1, d0, d1 = d
                out.write(
                    f"; ----- section={sec_name} chunk_rva=0x{sec_rva + t0:08X} "
                    f"size=0x{(t1 - t0):X} decode_rva=0x{sec_rva + d0:08X} "
                    f"decode_size=0x{(d1 - d0):X} mode={mode_used} -----\n"
                )
                if mode_used == 'auto->skipdata':
                    auto_skip += 1
                if err:
                    errors += 1
                for line in lines:
                    out.write(line + '\n')
                    if not line.startswith(';'):
                        insn_count += 1
                next_write += 1

        if jobs <= 1 or len(descs) == 1:
            for d in descs:
                i, sec_idx, _, sec_rva, t0, t1, d0, d1 = d
                sec_data = exec_sections[sec_idx][2]
                code = sec_data[d0:d1]
                _, lines, mode_used, err = worker_disasm_chunk(
                    i, mode, base + sec_rva + d0, code, base + sec_rva + t0, base + sec_rva + t1
                )
                pending[i] = (lines, mode_used, err)
                write_ready()
        else:
            with concurrent.futures.ProcessPoolExecutor(max_workers=jobs) as ex:
                inflight: dict[concurrent.futures.Future, int] = {}

                def submit_one() -> None:
                    nonlocal submit_idx
                    if submit_idx >= len(descs):
                        return
                    d = descs[submit_idx]
                    i, sec_idx, _, sec_rva, t0, t1, d0, d1 = d
                    sec_data = exec_sections[sec_idx][2]
                    code = sec_data[d0:d1]
                    fut = ex.submit(
                        worker_disasm_chunk,
                        i,
                        mode,
                        base + sec_rva + d0,
                        code,
                        base + sec_rva + t0,
                        base + sec_rva + t1,
                    )
                    inflight[fut] = i
                    submit_idx += 1

                while submit_idx < len(descs) and len(inflight) < max_inflight:
                    submit_one()

                while inflight:
                    done, _ = concurrent.futures.wait(
                        inflight.keys(),
                        return_when=concurrent.futures.FIRST_COMPLETED,
                    )
                    for fut in done:
                        i = inflight.pop(fut)
                        try:
                            _, lines, mode_used, err = fut.result()
                        except Exception as exc:
                            pending[i] = ([f'; <worker future error: {exc}>'], 'error', str(exc))
                        else:
                            pending[i] = (lines, mode_used, err)
                    write_ready()
                    while submit_idx < len(descs) and len(inflight) < max_inflight:
                        submit_one()

    return {
        'chunks': len(descs),
        'instruction_lines': insn_count,
        'errors': errors,
        'auto_skipdata_chunks': auto_skip,
        'chunk_size': chunk_size,
        'chunk_overlap': chunk_overlap,
    }


def analyze_pe(sample: Path, out_dir: Path, jobs: int) -> None:
    pe = pefile.PE(str(sample), fast_load=False)
    machine = pe.FILE_HEADER.Machine
    mode = machine_to_mode(machine)
    base = pe.OPTIONAL_HEADER.ImageBase
    entry_rva = pe.OPTIONAL_HEADER.AddressOfEntryPoint

    sections: list[SectionInfo] = []
    for sec in pe.sections:
        sections.append(
            SectionInfo(
                name=decode_name(sec.Name),
                rva=int(sec.VirtualAddress),
                raw_size=int(sec.SizeOfRawData),
                virtual_size=int(sec.Misc_VirtualSize),
                entropy=float(sec.get_entropy()),
                executable=bool(sec.Characteristics & IMAGE_SCN_MEM_EXECUTE),
            )
        )

    summary = {
        'file': str(sample),
        'sha256': sha256_file(sample),
        'size_bytes': sample.stat().st_size,
        'is_pe': True,
        'machine': f"0x{machine:04X}",
        'timestamp_utc': datetime.fromtimestamp(pe.FILE_HEADER.TimeDateStamp, tz=timezone.utc).isoformat(),
        'image_base': f"0x{base:016X}",
        'entrypoint_rva': f"0x{entry_rva:08X}",
        'jobs': jobs,
        'sections': [asdict(s) for s in sections],
        'warnings': [],
    }

    try:
        entry_off = pe.get_offset_from_rva(entry_rva)
        entry_code = pe.__data__[entry_off : entry_off + 0x1200]
        entry_lines, entry_mode = disasm_auto(
            mode,
            entry_code,
            base + entry_rva,
            base + entry_rva,
            base + entry_rva + len(entry_code),
        )
        if entry_mode == 'auto->skipdata':
            summary['warnings'].append('entrypoint used skipdata fallback')
    except Exception as exc:
        entry_lines = [f"<failed to disassemble entrypoint: {exc}>"]
        summary['warnings'].append(f"entrypoint disassembly error: {exc}")

    (out_dir / 'entrypoint.asm').write_text('\n'.join(entry_lines), encoding='utf-8')

    full_stats = write_full_text_parallel(pe=pe, mode=mode, out_path=out_dir / 'full_text.asm', jobs=jobs)
    summary['full_text'] = full_stats
    summary['warnings'].append(
        'fast parallel mode is approximate; for deterministic output, use a linear disassembler'
    )
    if full_stats['auto_skipdata_chunks'] > 0:
        summary['warnings'].append(
            f"{full_stats['auto_skipdata_chunks']} chunks used skipdata fallback"
        )

    (out_dir / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')


def analyze_raw(sample: Path, out_dir: Path, jobs: int) -> None:
    data = sample.read_bytes()
    mode = CS_MODE_64
    md = build_disassembler(mode, skipdata=True)
    lines = [f"0x{ins.address:016X}: {ins.mnemonic:8} {ins.op_str}" for ins in md.disasm(data, 0)]
    if not lines:
        lines = ['<no disassembly>']

    summary = {
        'file': str(sample),
        'sha256': sha256_file(sample),
        'size_bytes': sample.stat().st_size,
        'is_pe': False,
        'assumed_arch': 'x86_64',
        'jobs': jobs,
        'warnings': [
            'non-PE file: raw fallback mode used',
            'raw mode assumes x86_64; output may be incorrect for other architectures',
        ],
    }

    (out_dir / 'raw.asm').write_text('\n'.join(lines), encoding='utf-8')
    (out_dir / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')


def main() -> int:
    if len(sys.argv) != 3:
        print('Usage: convertTOAssembly <path_of_file> <save_folder_path>')
        return 1

    sample = Path(sys.argv[1]).expanduser().resolve()
    out_dir = Path(sys.argv[2]).expanduser().resolve()
    if not sample.exists() or not sample.is_file():
        print(f"[!] Invalid file path: {sample}")
        return 1

    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = max(1, os.cpu_count() or 1)

    print(f"[i] sample={sample}")
    print(f"[i] out={out_dir}")
    print(f"[i] jobs={jobs}")

    try:
        with sample.open('rb') as f:
            magic = f.read(2)
        if magic == b'MZ':
            analyze_pe(sample, out_dir, jobs)
        else:
            analyze_raw(sample, out_dir, jobs)
    except Exception as exc:
        print(f"[!] Failed: {exc}")
        return 2

    print(f"[+] Wrote: {out_dir / 'summary.json'}")
    if (out_dir / 'entrypoint.asm').exists():
        print(f"[+] Wrote: {out_dir / 'entrypoint.asm'}")
    if (out_dir / 'full_text.asm').exists():
        print(f"[+] Wrote: {out_dir / 'full_text.asm'}")
    if (out_dir / 'raw.asm').exists():
        print(f"[+] Wrote: {out_dir / 'raw.asm'}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
