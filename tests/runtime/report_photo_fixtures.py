"""Explicit trusted camera provenance for positive report-renderer fixtures."""


def oxblue_card(row, site_code):
    captured = row.get('captured_at') or row['date']+'T12:00:00+00:00'
    location = row.get('location_code') or 'oxblue-main'
    return {**row, 'captured_at':captured, 'location_code':location, 'is_demo':False,
        'photo_provenance':{'provider':'oxblue', 'kind':'camera_original',
            'site_code':site_code, 'location_id':'registered-fixture-camera',
            'location_code':location, 'file_id':row['file_id'],
            'source_sha256':'a'*64, 'captured_at':captured}}


def oxblue_manifest(rows):
    return {row['file_id']:{'kind':'photo','sha256':row['photo_provenance']['source_sha256']}
            for row in rows}
