#!/usr/bin/env python3
"""Download a bounded, reproducible CODa tiny pilot using verified ZIP byte ranges."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import struct
import urllib.request
import zlib
import zipfile

URL = 'https://web.corral.tacc.utexas.edu/texasrobotics/web_CODa/splits/CODa_tiny_split.zip'
SIZE = 9108343009
ETAG = '"336189151"'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def local(root, name):
    target = (root / name).resolve()
    if not target.is_relative_to(root.resolve()):
        raise ValueError('Archive member escapes data directory')
    return target


class RemoteZip(io.RawIOBase):
    def __init__(self):
        self.position = 0

    def seekable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=0):
        self.position = offset if whence == 0 else (self.position if whence == 1 else SIZE) + offset
        return self.position

    def read(self, size=-1):
        if size < 0:
            size = SIZE - self.position
        if not size:
            return b''
        start, end = self.position, min(SIZE - 1, self.position + size - 1)
        request = urllib.request.Request(URL, headers={'Range': f'bytes={start}-{end}', 'If-Match': ETAG})
        with urllib.request.urlopen(request, timeout=120) as response:
            if (response.status != 206 or response.headers.get('Content-Range') != f'bytes {start}-{end}/{SIZE}'
                    or response.headers.get('ETag') != ETAG):
                raise ValueError('Server did not return the pinned ZIP range/version')
            data = response.read()
        if len(data) != end - start + 1:
            raise ValueError('Truncated ZIP range')
        self.position += len(data)
        return data


def verify(root, manifest):
    for item in manifest['files']:
        data = local(root, item['name']).read_bytes()
        if (len(data) != item['bytes'] or digest(data) != item['sha256']
                or zlib.crc32(data) != item['crc32']):
            raise ValueError('Downloaded input changed: ' + item['name'])
    return len(manifest['files'])


def download(root):
    manifest_path = root / 'manifest.json'
    if manifest_path.exists():
        count = verify(root, json.loads(manifest_path.read_text()))
        print(f'Existing pilot verified: {count} files; no download')
        return
    root.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(RemoteZip()) as archive:
        entries = {entry.filename: entry for entry in archive.infolist()}
    frames = []
    for sequence in (0, 1):
        paired = []
        prefix = f'CODa_tiny/3d_comp/os1/{sequence}/'
        for name in entries:
            if name.startswith(prefix) and name.endswith('.bin'):
                number = int(name.rsplit('_', 1)[1][:-4])
                label = f'CODa_tiny/3d_bbox/os1/{sequence}/3d_bbox_os1_{sequence}_{number}.json'
                if label in entries:
                    paired.append((number, name, label))
        for number, name, label in sorted(paired)[:16]:
            frames.append({'sequence': sequence, 'frame_id': number, 'points': name, 'labels': label})
    if len(frames) != 32:
        raise ValueError('Pinned archive lacks the expected matched pilot')
    metadata = sorted(name for name, entry in entries.items() if entry.file_size and (
        name.startswith(('CODa_tiny/calibrations/0/', 'CODa_tiny/calibrations/1/')) or
        name in ('CODa_tiny/metadata/0.json', 'CODa_tiny/metadata/1.json',
                 'CODa_tiny/timestamps/0.txt', 'CODa_tiny/timestamps/1.txt')))
    names = metadata + [frame[key] for frame in frames for key in ('points', 'labels')]

    def fetch(name):
        info = entries[name]
        target = local(root, name)
        if target.exists():
            data = target.read_bytes()
        else:
            remote = RemoteZip()
            remote.seek(info.header_offset)
            block = remote.read(info.compress_size + 1024)
            header = block[:30]
            if header[:4] != b'PK\x03\x04':
                raise ValueError('Bad ZIP local header')
            name_length, extra_length = struct.unpack_from('<HH', header, 26)
            actual_name = block[30:30 + name_length].decode('utf-8')
            if actual_name != name:
                raise ValueError('ZIP local name differs from index')
            offset = 30 + name_length + extra_length
            compressed = block[offset:offset + info.compress_size]
            if len(compressed) != info.compress_size:
                raise ValueError('ZIP local header exceeds the bounded read')
            if info.compress_type == zipfile.ZIP_DEFLATED:
                data = zlib.decompress(compressed, -15)
            elif info.compress_type == zipfile.ZIP_STORED:
                data = compressed
            else:
                raise ValueError('Unsupported compression')
        if len(data) != info.file_size or zlib.crc32(data) != info.CRC:
            raise ValueError('ZIP size/CRC mismatch: ' + name)
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            pending = target.with_name(target.name + '.part')
            with pending.open('xb') as stream:
                stream.write(data)
            pending.rename(target)
        print('Verified ' + name, flush=True)
        return {'name': name, 'bytes': len(data), 'sha256': digest(data), 'crc32': info.CRC}

    with ThreadPoolExecutor(max_workers=4) as pool:
        files = list(pool.map(fetch, names))
    by_name = {item['name']: item for item in files}
    for frame in frames:
        stamps = (root / f"CODa_tiny/timestamps/{frame['sequence']}.txt").read_text().splitlines()
        frame['timestamp_ns'] = int(Decimal(stamps[frame['frame_id']]) * 10**9)
        for key in ('points', 'labels'):
            frame[key + '_sha256'] = by_name[frame[key]]['sha256']
    manifest = {'status': 'complete', 'dataset': 'UT Campus Object Dataset tiny 32-frame pilot',
        'source_url': URL, 'source_archive_bytes': SIZE, 'source_etag': ETAG,
        'source_point_kind': '3d_comp', 'selection': 'First16 numeric matched point/label frames each in sequences0and1; no label content or prediction selection',
        'tool_sha256': digest(Path(__file__).read_bytes()), 'frames': frames, 'files': files}
    pending = root / 'manifest.json.part'
    with pending.open('x') as stream:
        json.dump(manifest, stream, indent=2)
        stream.write('\n')
    pending.rename(manifest_path)
    print(f'Complete: {manifest_path}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=Path(__file__).resolve().parents[2] / 'CODa')
    parser.add_argument('--verify-only', action='store_true')
    args = parser.parse_args()
    if args.verify_only:
        print(f"Verified {verify(args.data_dir, json.loads((args.data_dir / 'manifest.json').read_text()))} files")
    else:
        download(args.data_dir)


if __name__ == '__main__':
    main()
