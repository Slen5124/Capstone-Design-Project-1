# Four-batch project publication plan

Goal: publish reviewed project source, preserving private operating state and the current working checkout.

- [x] Batch1: API/portal/database migration source; compare current deployed modules, parse Python and inspect credential boundaries.
- [x] Batch2: current FE source and portable build; retain map/photo/report changes, exclude customer photos and private data.
- [x] Batch3: Vision/report workers and deployment/owner tools; exclude unfinished hardware enrollment and all credentials.
- [x] Batch4: portable tests, public setup guide and CI; run full offline checks from the exact publication tree.
- [ ] Scan every staged file and all four commits for private material. Push four reviewed commits after test gates. Existing main API and deployed API snapshot stay in separate directories/processes. Verify remote commit and CI. Do not deploy or migrate AWS as part of Git publication.

Superseded API layout: the AWS canonical API consolidation now uses one src/backend and one Python test process.
