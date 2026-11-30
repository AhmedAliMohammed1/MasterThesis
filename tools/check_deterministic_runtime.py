#!/usr/bin/env python3
"""Check lossless outputs of the production runtime_repeat GPU executable."""
import argparse
import csv
import json
from pathlib import Path
import numpy as np
from investigate_detection_repeatability import read_rows, sha, write_json


def run(args):
    recipe = json.loads(args.recipe.read_text())
    frames = []
    artifacts = {}
    for frame in recipe['frames']:
        for variant, item in frame['inputs'].items():
            input_path = args.recipe.parent / 'inputs' / (item['id'] + '.bin')
            if sha(input_path) != item['sha256']:
                raise ValueError('Frozen input changed')
            hashes, counts, accepted, max_scores = [], [], [], []
            for repeat in range(recipe['repeats']):
                path = args.directory / (item['id'] + '-' + str(repeat) + '.bin')
                rows = read_rows(path)
                digest = sha(path)
                artifacts[path.name] = digest
                hashes.append(digest)
                counts.append(len(rows))
                accepted.append(int((rows[:, 8] >= recipe['confidence_threshold']).sum()))
                max_scores.append(float(rows[:, 8].max()) if len(rows) else None)
            frames.append({'source_index': frame['source_index'], 'variant': variant,
                           'ordered_output_bits_identical': len(set(hashes)) == 1,
                           'post_nms_counts': counts, 'published_counts': accepted,
                           'maximum_scores': max_scores})
    with (args.directory / 'timings.tsv').open() as stream:
        timings = list(csv.DictReader(stream, delimiter='\t'))
    if len(timings) != len(frames) * recipe['repeats']:
        raise ValueError('Incomplete timing records')
    metrics = {}
    for key in ('gpu_ms', 'decode_ms', 'nms_ms'):
        values = np.array([float(row[key]) for row in timings])
        if not np.isfinite(values).all() or np.any(values < 0):
            raise ValueError('Invalid timing')
        metrics[key] = {'median': float(np.median(values)), 'p95': float(np.quantile(values, .95))}
    result = {'recipe_sha256': sha(args.recipe), 'frames': frames, 'artifacts': artifacts,
              'inferences': len(timings), 'all_ordered_outputs_bit_identical': all(f['ordered_output_bits_identical'] for f in frames),
              'timings_ms': metrics, 'timing_limit': 'Includes all repeats, no warmup exclusions; GPU clocks/load are not controlled. Not an accuracy metric.'}
    write_json(args.directory / 'report.json', result)
    print(json.dumps({k: v for k, v in result.items() if k not in ('frames', 'artifacts')}, indent=2))
    if args.expect_stable and not result['all_ordered_outputs_bit_identical']:
        raise ValueError('Deterministic output check failed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--recipe', type=Path, required=True)
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--expect-stable', action='store_true')
    run(parser.parse_args())
