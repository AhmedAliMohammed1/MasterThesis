"""Pinned archive version/range validation and preserved local CODa inputs."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zlib

PATH = Path(__file__).resolve().parents[1] / 'tools/download_coda_pilot.py'
spec = importlib.util.spec_from_file_location('download_coda_pilot', PATH)
download = importlib.util.module_from_spec(spec)
spec.loader.exec_module(download)


class Response:
    def __init__(self, data=b'abc', **settings):
        self.status = settings.get('status', 206)
        self.headers = {'ETag': settings.get('etag', download.ETAG),
                        'Content-Range': settings.get('range', f'bytes 0-2/{download.SIZE}')}
        self.data = data
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def read(self): return self.data


class CodaDownloadTests(unittest.TestCase):
    def test_rejects_changed_version_ignored_range_and_truncated_payload(self):
        for response in [Response(etag='changed'), Response(status=200),
                         Response(range='bytes 1-3/4'), Response(data=b'ab')]:
            with self.subTest(response=response), patch.object(download.urllib.request, 'urlopen', return_value=response):
                with self.assertRaises(ValueError): download.RemoteZip().read(3)

    def test_range_request_is_pinned_and_position_advances(self):
        with patch.object(download.urllib.request, 'urlopen', return_value=Response()) as request:
            source = download.RemoteZip()
            self.assertEqual(source.read(3), b'abc')
            self.assertEqual(source.tell(), 3)
            headers = {k.lower(): v for k, v in request.call_args.args[0].headers.items()}
            self.assertEqual(headers['if-match'], download.ETAG)
            self.assertEqual(headers['range'], 'bytes=0-2')
            source.seek(-2, 2)
            self.assertEqual(source.tell(), download.SIZE-2)

    def test_existing_manifest_verifies_without_network_and_detects_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = b'original cloud'
            (root / 'cloud.bin').write_bytes(data)
            manifest = {'files': [{'name': 'cloud.bin', 'bytes': len(data),
                                  'sha256': download.digest(data), 'crc32': zlib.crc32(data)}]}
            (root / 'manifest.json').write_text(json.dumps(manifest))
            with patch.object(download.urllib.request, 'urlopen', side_effect=AssertionError('Network is unnecessary')):
                download.download(root)
            (root / 'cloud.bin').write_bytes(b'changed')
            with self.assertRaises(ValueError): download.verify(root, manifest)
            self.assertEqual((root / 'cloud.bin').read_bytes(), b'changed')

    def test_rejects_escaping_archive_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError): download.local(Path(directory), '../escape.bin')


if __name__ == '__main__': unittest.main()
