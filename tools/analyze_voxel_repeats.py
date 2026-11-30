#!/usr/bin/env python3
"""Compare installed voxel-plugin outputs independent of pillar/point row order."""
import argparse
import json
from pathlib import Path
import numpy as np
from investigate_detection_repeatability import canonical_rows, sha, write_json


def read_voxels(directory, identifier, repeat):
    prefix = directory / f'{identifier}-{repeat}'
    count = np.fromfile(str(prefix) + '-pillar_count.bin', dtype='<i4')
    if len(count) != 1 or not 0 < count[0] <= 10000:
        raise ValueError('Invalid pillar count')
    coords = np.fromfile(str(prefix) + '-coords.bin', dtype='<i4').reshape(-1, 4)
    features = np.fromfile(str(prefix) + '-features.bin', dtype='<f4').reshape(-1, 32, 10)
    if len(coords) != count[0] or len(features) != count[0] or not np.isfinite(features).all():
        raise ValueError('Invalid voxel output')
    keys = [tuple(int(x) for x in row) for row in coords]
    if len(set(keys)) != len(keys):
        raise ValueError('Duplicate voxel coordinates')
    return dict(zip(keys, features))


def compare_voxels(first, other):
    common = first.keys() & other.keys()
    raw_same = [key for key in common if canonical_rows(first[key][:, :4]) == canonical_rows(other[key][:, :4])]
    return {'missing_coordinates': len(first.keys() - other.keys()),
            'extra_coordinates': len(other.keys() - first.keys()),
            'pillars_with_different_selected_xyzi': len(common) - len(raw_same),
            'pillars_with_feature_variation_and_same_selected_xyzi': sum(
                canonical_rows(first[key]) != canonical_rows(other[key]) for key in raw_same),
            'pillars_with_any_feature_variation': sum(
                canonical_rows(first[key]) != canonical_rows(other[key]) for key in common)}


def run(output):
    recipe = json.loads((output / 'recipe.json').read_text())
    directory = output / 'voxel'
    result = {'recipe_sha256': sha(output / 'recipe.json'), 'frames': [], 'variants': {},
              'normalization': 'Coordinate-keyed pillar maps and exact row multisets remove only pillar/point serialization order.',
              'scope': 'Isolated installed VoxelGeneratorPlugin v1, FP32; configuration matches model contract. Separate diagnostic engine, not layer traces from production engine.',
              'artifacts': {}}
    for frame in recipe['frames']:
        for variant, item in frame['inputs'].items():
            first = read_voxels(directory, item['id'], 0)
            pairs = [compare_voxels(first, read_voxels(directory, item['id'], repeat)) for repeat in range(1, recipe['repeats'])]
            result['frames'].append({'source_index': frame['source_index'], 'variant': variant, 'pillars': len(first), 'pairs': pairs})
    for variant in recipe['variants']:
        frames = [f for f in result['frames'] if f['variant'] == variant]
        result['variants'][variant] = {
            'frames_with_changed_point_selection': sum(any(p['pillars_with_different_selected_xyzi'] for p in f['pairs']) for f in frames),
            'frames_with_feature_changes_despite_same_selection': sum(any(p['pillars_with_feature_variation_and_same_selected_xyzi'] for p in f['pairs']) for f in frames),
            'max_pillars_with_changed_selection': max(p['pillars_with_different_selected_xyzi'] for f in frames for p in f['pairs']),
            'max_pillars_with_features_changed_despite_same_selection': max(p['pillars_with_feature_variation_and_same_selected_xyzi'] for f in frames for p in f['pairs']),
            'coordinate_mismatches': sum(p['missing_coordinates'] + p['extra_coordinates'] for f in frames for p in f['pairs'])}
    for path in directory.iterdir():
        if path.is_file():
            result['artifacts'][str(path.relative_to(output))] = sha(path)
    write_json(output / 'voxel-report.json', result)
    print(json.dumps(result['variants'], indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    run(parser.parse_args().output)
