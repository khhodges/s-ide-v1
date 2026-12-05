#!/usr/bin/env python3
"""Explicitly authorized one-shot observer for a disposable fixed-target trial.

Start while the selected image is READY, before its separate START. Default
operation is observe-only. No installation, START, reset or retry is implemented.
"""
import argparse
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class Trial:
    def __init__(self, tag):
        self.prefix = f"FR1|{tag}|"
        self.partial = ""
        self.requested = self.armed = self.attempted = self.released = False
        self.wait_workers = self.after_workers = self.returns = 0
        self.lines = []

    def feed(self, text):
        self.partial += text
        if len(self.partial) > 8192:
            raise ValueError("Unterminated native output exceeded observer bound")
        while "\n" in self.partial:
            line, self.partial = self.partial.split("\n", 1)
            if not line.startswith(self.prefix):
                continue
            stage = line[len(self.prefix):]
            self.lines.append(line)
            if stage == "REQUEST|slot=5":
                if self.requested:
                    raise ValueError("Duplicate native request")
                self.requested = True
            elif stage == "ARMED":
                if not self.requested or self.armed:
                    raise ValueError("ARMED without one fresh request")
                self.armed = True
            elif stage == "WORKER":
                if self.requested and self.armed:
                    if self.released:
                        self.after_workers += 1
                    elif not self.attempted:
                        self.wait_workers += 1
            elif stage == "RELEASED":
                if not self.attempted or self.released:
                    raise ValueError("Unexpected or duplicate release")
                self.released = True
            elif stage == "CALL_RETURNED":
                if not self.released:
                    raise ValueError("Requester returned before released delivery")
                self.returns += 1
            else:
                raise ValueError(f"Unexpected trial record: {stage}")

    @property
    def ready(self):
        return self.requested and self.armed and self.wait_workers >= 3 and not self.attempted

    def mark_attempt(self):
        if not self.ready:
            raise ValueError("One request and three waiting-worker turns required; no retries")
        self.attempted = True

    @property
    def complete(self):
        return self.released and self.returns >= 3 and self.after_workers >= 3


def main():
    import requests

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ide", required=True)
    parser.add_argument("--device-uid", required=True)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--bundle", required=True)
    parser.add_argument("--evidence", required=True)
    parser.add_argument("--deliver-once", action="store_true",
                        help="Use only after explicit approval for this physical payload delivery")
    parser.add_argument("--seconds", type=int, default=300)
    args = parser.parse_args()
    if not args.ide.startswith("https://") or not 1 <= args.seconds <= 3600:
        parser.error("Use an HTTPS IDE and a bounded 1–3600 second observation")
    candidate = json.loads(Path(args.candidate).read_text())
    bundle = json.loads(Path(args.bundle).read_text())
    from scripts.export_genesis_image_bundle import export_bundle
    export_bundle(bundle, bundle["name"])  # Validate both retained byte identities.
    if candidate["artifactSha256"] != bundle["artifact_sha256"]:
        raise ValueError("Candidate and portable image differ")
    if candidate["lazyPacketSha256"] != bundle["lazy_packet_sha256"]:
        raise ValueError("Candidate and portable packet differ")
    base = args.ide.rstrip("/")

    def get(path, **params):
        response = requests.get(base + path, params=params, timeout=(5, 20))
        response.raise_for_status()
        return response.json()

    status = get("/hardware/wukong/status")
    initial = status["runtime_upload_ack"]
    target = status["physical_target"]
    if (not target["live"] or target["device_uid"] != args.device_uid
            or status["hardware_controls"]["state"] != "ready"
            or status["hardware_controls"]["image_sha256"] != candidate["artifactSha256"]
            or initial.get("ok") is not True or initial.get("genesis_action") != "install"
            or initial.get("session_id") != target["session_id"]):
        raise ValueError("Start this observer after matching READY, before START")
    epoch, session = initial["genesis_epoch"], target["session_id"]
    cursor = status["server_seq"]
    record = dict(scope="physical fixed-target diagnostic; not a generic library service",
                  deviceUid=args.device_uid, session=session, epoch=epoch,
                  imageSha256=candidate["artifactSha256"], baselineSeq=cursor,
                  deliveryAttempted=False, complete=False, events=[])
    output = Path(args.evidence)
    # Exclusive creation prevents restart from silently delivering again.
    with output.open("x") as handle:
        json.dump(record, handle, indent=2)

    def save():
        output.write_text(json.dumps(record, indent=2) + "\n")

    trial = Trial(candidate["runTag"])
    deadline = time.monotonic() + args.seconds
    print("Observer armed before START; no START command will be sent.", flush=True)
    try:
        while time.monotonic() < deadline:
            status = get("/hardware/wukong/status")
            live = status["physical_target"]
            if (not live["live"] or live["device_uid"] != args.device_uid
                    or live["session_id"] != session):
                raise ValueError("Selected live board/session changed; no retry")
            controls = status["hardware_controls"]
            if controls["image_sha256"] != candidate["artifactSha256"]:
                raise ValueError("Selected image changed")
            events = get("/hardware/wukong/events", after=cursor)
            if events["server_seq"] < cursor or events["queue_min_seq"] > cursor + 1:
                raise ValueError("Event history restarted or overflowed")
            for event in events["events"]:
                if event["seq"] <= cursor:
                    continue
                record["events"].append(event)
                trial.feed(event.get("console", ""))
                cursor = event["seq"]
            if trial.ready and args.deliver_once:
                ack = status["runtime_upload_ack"]
                # Native UART may arrive before the separate START receipt.
                # Preserve the request and wait; never infer RUNNING from text.
                if controls["state"] == "ready" and ack.get("genesis_action") == "install":
                    save()
                    time.sleep(1)
                    continue
                if (controls["state"] != "running" or ack.get("ok") is not True
                        or ack.get("genesis_action") != "start"
                        or ack.get("session_id") != session
                        or ack.get("genesis_epoch") != epoch
                        or status["pending_command"] or status["upload_in_flight"]):
                    raise ValueError("No matching idle RUNNING admission for delivery")
                trial.mark_attempt()
                record["deliveryAttempted"] = True
                record["waitWorkerTurns"] = trial.wait_workers
                save()  # Persist attempt before the sole POST, even on HTTP timeout.
                payload = dict(
                    genesis_approved=True, native_receiver_armed=True,
                    genesis_epoch=epoch, image_sha256=candidate["artifactSha256"],
                    lazy_packet_sha256=bundle["lazy_packet_sha256"],
                    target_device_uid=args.device_uid, target_session_id=session)
                headers = {}
                if os.environ.get("REPORT_TOKEN"):
                    headers["Authorization"] = "Bearer " + os.environ["REPORT_TOKEN"]
                response = requests.post(base + "/api/namespace-image/genesis-lazy",
                                         json=payload, headers=headers, timeout=(5, 30))
                record["deliveryHttpStatus"] = response.status_code
                response.raise_for_status()
                reply = response.json()
                record["deliveryResponse"] = reply
                if reply.get("ok") is not True or reply.get("queued") is not True:
                    raise ValueError("Delivery was not accepted; no retry")
                print("One delivery queued after continued worker progress.", flush=True)
            if trial.complete:
                ack = status["runtime_upload_ack"]
                queued = record.get("deliveryResponse", {})
                if (queued.get("id") is not None and ack.get("id") == queued["id"]
                        and ack.get("ok") is True and ack.get("genesis_lazy") == "ram-verified"
                        and ack.get("session_id") == session and ack.get("genesis_epoch") == epoch
                        and ack.get("genesis_packet_sha256") == bundle["lazy_packet_sha256"]
                        and ack.get("genesis_image_sha256") == candidate["artifactSha256"]):
                    record.update(complete=True, acknowledgement=ack,
                                  callerTurns=trial.returns, subsequentWorkerTurns=trial.after_workers)
                    print("PASS: request, delayed delivery, original CALL returns, worker continues.")
                    break
            save()
            time.sleep(1)
        else:
            record["outcome"] = "Observer limit reached; no native timeout or command retry"
    except BaseException as exc:
        record["outcome"] = f"{type(exc).__name__}: observer stopped; inspect receipt; no retry"
        raise
    finally:
        record["nativeLines"] = trial.lines
        save()


if __name__ == "__main__":
    main()
