# Halo room integration

Base f89a209. The phone room is a standalone HTML payload. Keep Halo inside
that payload and reuse its existing session, screen canvases, shortcut lift
and plan handlers. The native Android activity renders separate feeds.
Coordinate merges with hands-batch2 and wrist-music on issue #1. The latter
supplies wristPose and wristTarget. Keep only one gesture recognizer on merge.

## Proposed optional host bridge

No new requests by default. Claude to review these proposed authenticated
same-origin routes before enabling a bridge. Keep existing viewer permissions
and require explicit control authority for writes.

* GET /media returns {title,artist,playing,artUrl,revision} with local artwork.
* POST /media/control takes {action,revision} for previous, play, pause or next.
  Return updated state or 409 on stale revision. Publish media changes as
  splice:media DOM events with the same detail. Until available use a
  clearly marked silent local demo.
* GET /devices returns [{id,name,slots,online}]. Publish splice:devices with
  the full list on changes. Until then group existing room slots locally.
* Dispatch splice:gaze with detail {x,y} in viewport CSS pixels, or null on
  loss. Highlight only. Use room centre as fallback. No camera data leaves
  the viewer for Halo.
* Assistant is a local selection preview only. Future POST /assistant
  would take {scope,question} after consent and return {answer}. No implicit
  screen sharing, captures or remote actions.

On 401 or 403 disable remote controls. Never retry commands automatically.
No changes to frame pacing, capture, relay leases or input protocol.
