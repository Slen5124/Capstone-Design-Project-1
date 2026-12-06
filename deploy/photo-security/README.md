# Photo inspection and camera intake

Camera intake uses a separate photo guard process to decode untrusted images.
The supplied systemd units are examples:
review their paths, dedicated users, group memberships, resource limits and
filesystem permissions before using them in a deployment. Keep the device
registry private; `devices.example.json` contains no devices or credentials.

The guard listens on a local Unix socket. Configure authorized clients with
`ALO_PHOTO_GUARD_SOCKET` and start the guard before camera intake. A missing guard is an error, not a
reason to decode the image in the API process. `requirements.txt` lists the
guard's Python dependencies. The environment variable
`ALO_PHOTO_GUARD_DEV_CHILD=1` enables a local child for development tests only.
Existing surface image-quality handling has not been migrated to this guard in
this release; its integration and deployment require separate validation.

Do not commit real images, device registries, credentials or service secrets.
