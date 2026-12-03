# Current web client

The 2026-12-03 deployed native UI HTML/JS/CSS is the source baseline here; older `prototype/public-demo` remains a separate demo. `npm run build` copies `src` to `dist`; `npm start` serves on loopback port4318. Native pages use the authenticated portal/session gateway and require API/site setup. A static preview is not an authenticated deployment.

Open `aws-index.html` or `aws-02-field-submission.html` through the gateway. Client photo and report bytes are deliberately excluded. The example demo fixtures were already reviewed for public release; they are not production state. Fonts are optional external deployment assets; `fonts.css` has system fallbacks. Preserve upstream licenses if installing fonts.

The API, site scope, daily photo cache, review/resubmission, site lifecycle, reports and map modules are included. This publication changes no AWS service. `npm test` exercises the listed source-level contracts; it does not prove actual phone, GPU, camera or multiuser network performance.
