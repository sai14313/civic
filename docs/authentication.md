# CivicConnect account roles

Citizen registration is open. Creating an Admin account requires the
`CIVICCONNECT_ADMIN_INVITE_CODE` environment variable to be configured on the
server and the matching invite code entered during registration. Without a
configured code, Admin registration is disabled; the backend never trusts the
role selector alone.

For a local PowerShell session, configure the invite before starting the API:

```powershell
$env:CIVICCONNECT_ADMIN_INVITE_CODE = "replace-with-a-private-invite-code"
python -m uvicorn civicconnect.backend.main:app --host 127.0.0.1 --port 8000
```

Give the invite code only to people who should be able to create an Admin
account. The existing database password hashing and login flow are reused.

Report statistics are available only to authenticated Admin accounts. The
homepage requests them after Admin login and clears/hides them on logout or
when a Citizen signs in. Citizens can still browse reports and submit reports
after signing in.

Report submissions require authentication. The backend determines the report
owner and role from the signed-in account; a client-supplied user ID cannot
assign a report to another account. Select a location by placing or dragging
the map pin, or use the browser's current-location permission. Coordinates are
stored for map use and are not entered manually.

Photo uploads are validated by their decoded image format, file size, pixel
dimensions, and basic quality heuristics. CivicConnect records a per-upload
verification ID, SHA-256 hash, perceptual hash, visual color signature, image
dimensions, available EXIF summary, and verification result. Exact and
perceptual duplicates are rejected before the location step; possible
screenshots are also rejected by default. Thresholds can be configured with
`CIVICCONNECT_PHASH_DUPLICATE_DISTANCE` (default `8`),
`CIVICCONNECT_VISUAL_SIMILARITY_THRESHOLD` (default `0.97`), and
`CIVICCONNECT_REJECT_POSSIBLE_SCREENSHOTS` (default `true`).

A passed result means only that the image passed the configured validity,
basic quality, duplicate, and screenshot checks and appears unique within
CivicConnect. It does not prove that an image is genuine or unedited. The demo
image classifier is not a real authenticity, manipulation, AI-generation, or
issue-relevance detector, so those results are recorded as unavailable and
must be reviewed by an administrator when needed. Missing EXIF alone is not a
failure; metadata that identifies common editing software is flagged for admin
review rather than automatically rejected.

The backend checks the authenticated owner, persisted verification result,
duplicate and quality states, image-file integrity, and saved map location
before accepting report submission. Citizens see only a simple verification
message; detailed hashes and check results are available only through the
admin review API.
