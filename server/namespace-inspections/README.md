# Source and editor inspection

The source data capsule retains the original diagnostic sources, not current
library files. Each source was checked against the original preparation report's
source hash and recompiled offline to compare every header/instruction word with
the selected frozen body (localized C-list words remain those of the exact body).
The server independently checks the pinned capsule hash, source hashes and code
hashes before exposing a slot. Retained source/API declarations are explicitly
separate from embedded content. The Lazy target opens the separate reviewed
payload and never claims that its body was present in the original image.

# Named diagnostic Namespace inspections

`free-running-lazy.json` retains the exact original image and separate payload
from the owner's physical free-running Lazy CALL trial. Its compressed image
expands to 128 KiB; its SHA-256 is independently pinned in the reader.

The owner requested the public names **NamespaceOne** (base byte zero) and
**NamespaceTwo** (base byte 65536). These are naming metadata only. Do not
regenerate the tested image, relocate its descriptors, substitute current
library revisions or infer a live RAM snapshot from these inspection bytes.

The primary original image reserves slot 5 but lacks its executable body.
The separately retained Lazy payload is not spliced into the original image.
The secondary Namespace was inactive during this diagnostic.
