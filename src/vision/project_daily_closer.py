"""Model-free scheduler for closing due daily Vision records."""
from __future__ import annotations

import logging
import os
from urllib.parse import quote
from uuid import UUID, uuid4

from project_daily_worker import APIClient, APIError, _read_token, _site_codes


LOG=logging.getLogger('alo.vision.closer')


def close_due_days(client, site):
    site_path=quote(site,safe='')
    closures=client.get_json(
        f'/api/v1/sites/{site_path}/vision-daily-closures?limit=50').get('items',[])
    for item in closures:
        daily_id=item.get('daily_record_id')
        try:
            if not isinstance(daily_id,str) or str(UUID(daily_id))!=daily_id:
                raise ValueError
        except ValueError:
            LOG.warning('daily_close_skipped site=%s reason=invalid_daily_id',site)
            continue
        payload={
            'id':str(uuid4()),
            'expected_selection_version':item['expected_selection_version'],
            'candidates_digest':item['candidates_digest'],
        }
        try:
            _,receipt=client.post_json(
                f'/api/v1/sites/{site_path}/daily-records/{daily_id}/finalize',payload)
        except APIError as exc:
            if exc.status in {401,403}:
                raise
            LOG.info('daily_close_pending site=%s daily=%s status=%s',site,daily_id,exc.status)
            continue
        LOG.info('daily_closed site=%s daily=%s state=%s official=%s observations=%s',
                 site,daily_id,receipt.get('selection_state'),
                 receipt.get('selected_candidate_is_official'),receipt.get('observations_created'))


def main():
    logging.basicConfig(level=os.environ.get('ALO_VISION_LOG_LEVEL','INFO').upper(),
                        format='%(asctime)s %(levelname)s %(name)s %(message)s')
    sites=_site_codes()
    token=_read_token()
    client=APIClient(os.environ.get('ALO_VISION_API_BASE','http://127.0.0.1:8002'),token)
    for site in sites:
        close_due_days(client,site)


if __name__=='__main__':
    main()
