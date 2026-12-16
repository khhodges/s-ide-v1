"""Explicit Genesis whole-image operations; legacy projection remains separate."""
import base64
import hashlib
from pathlib import Path
import re
import struct
import time

from flask import jsonify, request

from shared.genesis_image import PROTOCOL, image_metadata
from hardware.direct_receive_protocol import frame as direct_frame


def _approved_lazy_packet(encoded, claimed_digest, prepared):
    """Validate and bind one exact DRX1 packet to an approved image install."""
    packet = base64.b64decode(encoded, validate=True)
    digest = hashlib.sha256(packet).hexdigest()
    if not isinstance(claimed_digest, str) or not re.fullmatch(
            r"[0-9a-f]{64}", claimed_digest) or claimed_digest != digest:
        raise ValueError("Lazy packet digest does not match the reviewed bytes")
    if len(packet) < 48 or packet[:4] != b"DRX1":
        raise ValueError("Genesis install requires a complete reviewed DRX1 packet")
    namespace = int.from_bytes(packet[4:20], "little")
    slot, session, request_id, ticket, words = struct.unpack_from("<IQIQI", packet, 20)
    payload = packet[48:]
    if namespace != int(prepared["boot_namespace"], 16):
        raise ValueError("Lazy packet Namespace does not match the installed image")
    try:
        canonical = direct_frame(
            namespace=namespace, slot=slot, session=session,
            request=request_id, ticket=ticket, payload=payload)
    except (TypeError, ValueError, struct.error) as exc:
        raise ValueError(f"Invalid reviewed Lazy packet: {exc}") from exc
    if canonical != packet or words * 4 != len(payload):
        raise ValueError("Lazy packet framing is not canonical")
    return packet, digest


_QUERY_LIFECYCLE_STATES = frozenset({
    "idle", "loading", "verifying", "ready", "running", "failed",
})


def invalidate_for_reset(backend, target):
    """Forget lifecycle admission after an unrelated reset/replacement command."""
    for name in ("_wukong_genesis_ready", "_wukong_genesis_running",
                 "_wukong_genesis_last_query", "_wukong_genesis_last_inspect"):
        state = getattr(backend, name, None)
        if state and state.get("target") == target:
            setattr(backend, name, None)


def interrupted_upload(backend, target):
    """Identify old-session tracking only; never infer that UART work stopped."""
    delivery = getattr(backend, "_wukong_cmd_delivery", None) or {}
    if (getattr(backend, "_upload_in_flight", False) and
            getattr(backend, "_wukong_pending_cmd", None) is None and
            delivery.get("protocol") == PROTOCOL and
            delivery.get("cmd") == "u" and
            delivery.get("consumed_ts") is not None and
            delivery.get("write_ok") is None and
            not delivery.get("tracking_abandoned") and
            delivery.get("target_device_uid") == target.get("device_uid") and
            delivery.get("target_session_id") and target.get("bridge_session") and
            delivery["target_session_id"] != target["bridge_session"]):
        return dict(id=delivery["id"], session_id=delivery["target_session_id"])
    return None


def control_status(backend, target, bridge=None, ack=None):
    """Public control capabilities only; never expose retained image bytes."""
    bridge = bridge or getattr(backend, "_wukong_bridge_info", {})
    ack = ack or getattr(backend, "_wukong_upload_ack", {})
    states = [getattr(backend, name, None) for name in (
        "_wukong_genesis_ready", "_wukong_genesis_running",
        "_wukong_genesis_pending", "_wukong_genesis_selected",
        "_wukong_genesis_last_query", "_wukong_genesis_last_inspect")]
    matching = [s for s in states if s and s.get("target") == target]
    ack_matches = (ack.get("target_device_uid") == target.get("device_uid") and
                   ack.get("session_id") == target.get("bridge_session") and
                   str(ack.get("artifact_identity", "")).startswith(PROTOCOL + ":"))
    genesis = bool(matching or ack_matches or (
        bridge.get("protocol") == PROTOCOL and
        bridge.get("device_uid") == target.get("device_uid") and
        bridge.get("session_id") == target.get("bridge_session")))
    selected = getattr(backend, "_wukong_genesis_selected", None)
    selected = selected if selected and selected.get("target") == target else None
    ready = getattr(backend, "_wukong_genesis_ready", None)
    running = getattr(backend, "_wukong_genesis_running", None)
    running_match = running if running and running.get("target") == target else None
    last_query = getattr(backend, "_wukong_genesis_last_query", None)
    query_match = last_query if last_query and last_query.get("target") == target else None
    last_inspect = getattr(backend, "_wukong_genesis_last_inspect", None)
    inspect_match = last_inspect if last_inspect and last_inspect.get("target") == target else None
    state = ("ready" if ready and ready.get("target") == target else
             "running" if running_match else "unconfirmed")
    hard_fault = bool(
        (running_match and running_match.get("hard_fault")) or
        (query_match and query_match.get("hard_fault") and query_match.get("state") == "running") or
        (inspect_match and inspect_match.get("hard_fault") and inspect_match.get("state") == "running") or
        (ack_matches and ack.get("genesis_hard_fault") is True and state == "running"))
    unknown = (not genesis and bridge.get("protocol") not in (PROTOCOL, "legacy")
               and isinstance(bridge.get("bridge_version"), int)
               and bridge["bridge_version"] >= 30)
    return dict(mode="genesis" if genesis else "unknown" if unknown else "legacy", state=state,
                hard_fault=hard_fault,
                last_query=(dict(
                    id=query_match["id"],
                    state=query_match["state"],
                    epoch=query_match["epoch"],
                    hard_fault=bool(query_match["hard_fault"]),
                    received_ts=query_match["received_ts"],
                ) if query_match else None),
                last_inspect=(dict(
                    id=inspect_match["id"],
                    state=inspect_match["state"],
                    epoch=inspect_match["epoch"],
                    hard_fault=bool(inspect_match["hard_fault"]),
                    live_header=inspect_match.get("live_header"),
                    received_ts=inspect_match["received_ts"],
                ) if inspect_match else None),
                interrupted_upload=interrupted_upload(backend, target),
                restart_available=bool(selected),
                image_sha256=selected["prepared"]["artifact_sha256"] if selected else None,
                reason=("Genesis uses image reload and START; Step, Halt and breakpoints are unavailable."
                        if genesis else "Bridge protocol is unconfirmed. Update the bridge or install the reviewed Genesis image."
                        if unknown else "Legacy debugger controls"))


def register(app, backend):
    backend._wukong_genesis_ready = None
    backend._wukong_genesis_pending = None
    backend._wukong_genesis_running = None
    backend._wukong_genesis_last_lazy_receipt = None
    backend._wukong_genesis_last_query = None
    backend._wukong_genesis_last_inspect = None
    backend._wukong_genesis_selected = None

    def clear_interrupted():
        ok, error = backend._wukong_control_auth()
        if not ok:
            return error
        data = request.get_json(silent=True)
        if (not isinstance(data, dict) or
                data.get("previous_bridge_stopped") is not True):
            return jsonify(ok=False, queued=False, error=(
                "Confirm that all previous bridge processes have stopped. "
                "This clears server tracking only; board outcome remains unconfirmed.")), 400
        with backend._wukong_command_lock:
            target, error = backend._wukong_target_error(data)
            if error:
                return backend._wukong_target_rejection(error)
            with backend._upload_in_flight_lock:
                interrupted = interrupted_upload(backend, target)
                if (not interrupted or
                        type(data.get("interrupted_command_id")) is not int or
                        data["interrupted_command_id"] != interrupted["id"] or
                        data.get("interrupted_session_id") != interrupted["session_id"]):
                    return jsonify(ok=False, queued=False, error=(
                        "Interrupted operation changed or is not from an old bridge session. "
                        "Refresh status; no tracking or board state was changed.")), 409
                delivery = backend._wukong_cmd_delivery
                delivery["tracking_abandoned"] = True
                delivery["tracking_abandoned_ts"] = time.time()
                # Do not manufacture a failed write or READY evidence. Late
                # receipts fail pending-operation admission after this point.
                backend._wukong_genesis_pending = None
                for name in ("_wukong_genesis_ready", "_wukong_genesis_running",
                             "_wukong_genesis_selected", "_wukong_genesis_last_query",
                             "_wukong_genesis_last_inspect"):
                    setattr(backend, name, None)
                backend._wukong_run_unlocked = False
                backend._wukong_runtime_identity = None
                backend._wukong_uploaded_trace_map = {}
                with backend._wukong_upload_ack_lock:
                    backend._wukong_upload_ack = {}
                with backend._wukong_hw_entry_lock:
                    backend._wukong_pending_entry_slot = None
                    backend._wukong_pending_thread_contexts = []
                backend._upload_in_flight = False
        return jsonify(ok=True, cleared=True, queued=False,
                       board_outcome="unconfirmed", id=interrupted["id"])

    app.add_url_rule(
        "/api/namespace-image/genesis-clear-interrupted",
        "genesis_clear_interrupted", clear_interrupted, methods=["POST"])

    def queue(action, override_data=None):
        restart = action == "restart"
        action = "install" if restart else action
        ok, error = backend._wukong_control_auth()
        if not ok:
            return error
        data = override_data if override_data is not None else request.get_json(silent=True)
        if not isinstance(data, dict) or data.get("genesis_approved") is not True:
            return jsonify(ok=False, queued=False, error=(
                "Explicit Genesis approval is required. No hardware command was queued.")), 400
        try:
            selected = None
            if restart:
                with backend._wukong_command_lock:
                    selected = backend._wukong_genesis_selected
                if not selected:
                    raise ValueError("No exact image is retained for restart. Install the reviewed image through Genesis first.")
                if any(key in data for key in ("source_image_base64", "lazy_packet_base64",
                                                "lazy_packet_sha256", "namespace_base",
                                                "system_slot", "sr_slot")):
                    raise ValueError("Restart uses only the retained image and its original roles and packet")
                raw, prepared = selected["raw"], selected["prepared"]
                if data.get("artifact_sha256") != prepared["artifact_sha256"]:
                    raise ValueError("Selected restart image changed; refresh board status")
                packet = selected.get("lazy_packet")
                packet_digest = selected.get("lazy_packet_sha256")
                runtime_provenance = selected.get("runtime_provenance")
            elif action == "install":
                raw = base64.b64decode(data.get("source_image_base64", ""), validate=True)
                if data.get("system_slot") is None or data.get("sr_slot") is None:
                    raise ValueError("Genesis requires selected SYSTEM and SR role slots")
                prepared = image_metadata(
                    raw, namespace_base=data.get("namespace_base", 0),
                    system_slot=data["system_slot"], sr_slot=data["sr_slot"])
                packet = packet_digest = None
                if ("lazy_packet_base64" in data or "lazy_packet_sha256" in data):
                    packet, packet_digest = _approved_lazy_packet(
                        data.get("lazy_packet_base64", ""),
                        data.get("lazy_packet_sha256", ""), prepared)
                runtime_provenance = data.get("runtime_provenance")
                if runtime_provenance is not None and not isinstance(runtime_provenance, list):
                    raise ValueError("runtime_provenance must be a list of provenance records")
            else:
                saved = backend._wukong_genesis_ready
                if not saved:
                    raise ValueError("No Genesis image is confirmed READY; install one first")
                raw, prepared = saved["raw"], saved["prepared"]
                if ("namespace_base" in data and
                        data["namespace_base"] != prepared["namespace_base"]):
                    raise ValueError(
                        "Selected Genesis root Namespace changed; install that root before START")
                for role in ("system_slot", "sr_slot"):
                    if role in data and data[role] != prepared[role]:
                        raise ValueError("Selected Genesis roles changed; install again before START")
            claimed = data.get("artifact_sha256")
            # Derive identity automatically; copying a digest is not an
            # operator confirmation step. Detect conflicting optional input.
            if "artifact_sha256" in data and claimed != prepared["artifact_sha256"]:
                raise ValueError("Supplied digest does not match the selected Genesis image")
        except (ValueError, TypeError, KeyError) as exc:
            return jsonify(ok=False, queued=False, error=str(exc)), 400
        with backend._wukong_command_lock:
            target, error = backend._wukong_target_error(data)
            if error:
                return backend._wukong_target_rejection(error)
            if restart and (backend._wukong_genesis_selected is not selected or
                            selected["target"] != target):
                return jsonify(ok=False, queued=False, error=(
                    "Retained restart image or selected board session changed")), 409
            if backend._wukong_pending_cmd is not None:
                return jsonify(ok=False, queued=False, error="Another hardware command is pending"), 409
            if action == "start":
                saved = backend._wukong_genesis_ready
                if (not saved or saved["prepared"] != prepared or
                        saved["target"] != target):
                    return jsonify(ok=False, queued=False, error=(
                        "The READY image or selected board changed; install again")), 409
            with backend._upload_in_flight_lock:
                if backend._upload_in_flight:
                    return jsonify(ok=False, queued=False, error="Image operation already in progress"), 409
                backend._upload_in_flight = True
            backend._wukong_cmd_id += 1
            command_id = backend._wukong_cmd_id
            identity = {key: prepared[key] for key in (
                "artifact_sha256", "artifact_size", "artifact_identity")}
            command = dict(
                cmd="u", protocol=PROTOCOL, action=action,
                id=command_id, data=base64.b64encode(raw).decode("ascii"),
                namespace_base=prepared["namespace_base"],
                system_slot=prepared["system_slot"], sr_slot=prepared["sr_slot"],
                **target, **identity, target_device_uid=target["device_uid"],
                target_session_id=target["bridge_session"])
            if action == "start":
                command["genesis_epoch"] = saved["epoch"]
            backend._wukong_genesis_ready = None
            backend._wukong_genesis_running = None
            backend._wukong_genesis_last_query = None
            backend._wukong_genesis_last_inspect = None
            if action == "install":
                backend._wukong_genesis_last_lazy_receipt = None
            backend._wukong_run_unlocked = False
            backend._wukong_runtime_identity = None
            backend._wukong_uploaded_trace_map = {}
            with backend._wukong_upload_ack_lock:
                backend._wukong_upload_ack = {}
            with backend._wukong_hw_entry_lock:
                backend._wukong_pending_entry_slot = None
                backend._wukong_pending_thread_contexts = []
            backend._wukong_cmd_delivery = dict(
                id=command_id, cmd="u", protocol=PROTOCOL, action=action,
                queued_ts=time.time(), consumed_ts=None, write_ok=None,
                write_error="", write_ts=None, **identity,
                target_device_uid=target["device_uid"],
                target_session_id=target["bridge_session"])
            # Do not put binary/private pending state in the JSON delivery log.
            pending = dict(saved) if action == "start" else {}
            pending.update(
                id=command_id, raw=raw, prepared=prepared, target=target,
                action=action)
            if action == "install" and packet is not None:
                pending.update(
                    lazy_packet=packet, lazy_packet_sha256=packet_digest)
            if action == "install" and runtime_provenance is not None:
                pending["runtime_provenance"] = runtime_provenance
            backend._wukong_genesis_pending = pending
            backend._wukong_pending_cmd = command
        return jsonify(ok=True, queued=True, id=command_id, action=action, **identity)

    def queue_hp35_pocket_install():
        ok, error = backend._wukong_control_auth()
        if not ok:
            return error
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or body.get("genesis_approved") is not True:
            return jsonify(ok=False, queued=False, error=(
                "Explicit Genesis approval is required. No hardware command was queued.")), 400
        try:
            from server.pocket_fpga_candidate import COMPACT_CAPSULE, read_capsule
            raw, payload, capsule = read_capsule(COMPACT_CAPSULE)
            meta = image_metadata(raw, namespace_base=0, system_slot=7, sr_slot=4)
            ns_int = int(meta["boot_namespace"], 16)
            ld = next(
                a["lazyDelivery"]
                for a in capsule["candidateReport"]["artifactSelections"]
                if a.get("lazyDelivery")
            )
            lazy_pkt = direct_frame(
                namespace=ns_int,
                slot=ld["targetSlot"],
                session=ld["session"],
                request=ld["request"],
                ticket=ld["ticket"],
                payload=payload,
            )
            lazy_sha = hashlib.sha256(lazy_pkt).hexdigest()
            if lazy_sha != capsule.get("lazyPacketSha256"):
                raise ValueError("PocketFPGACompactCandidate DRX1 Lazy packet digest mismatch")
        except (OSError, ValueError, KeyError, StopIteration) as exc:
            return jsonify(ok=False, queued=False, error=str(exc)), 409
        payload_data = dict(
            genesis_approved=True,
            target_device_uid=body.get("target_device_uid"),
            target_session_id=body.get("target_session_id"),
            source_image_base64=base64.b64encode(raw).decode("ascii"),
            namespace_base=0,
            system_slot=7,
            sr_slot=4,
            lazy_packet_base64=base64.b64encode(lazy_pkt).decode("ascii"),
            lazy_packet_sha256=lazy_sha,
        )
        return queue("install", override_data=payload_data)

    def get_hp35_pocket_baseline():
        baseline_dir = (
            Path(__file__).resolve().parent
            / "build-snapshots"
            / "revisions"
            / "namespace"
            / "d6235fc85c821778f30bdce6eddcacbf2bcb29cae3453269312027cfa6039594"
        )
        sim_path = baseline_dir / "simulation.bin"
        expected_sha = "a27157e914ae923c8b3cb96c245b9ce2ba706b74fb91340bf657505785d324c8"
        expected_cfg_sha = "95d7cf214711c60f5878ad68ef03dce9665962678b66e779e07dba166f4185ed"
        try:
            raw = sim_path.read_bytes()
        except OSError as exc:
            return jsonify(ok=False, error=f"Verified PocketLab baseline image is missing: {exc}"), 409
        actual_sha = hashlib.sha256(raw).hexdigest()
        if len(raw) != 65536 or actual_sha != expected_sha:
            return jsonify(
                ok=False,
                error="Verified PocketLab baseline image integrity check failed. No bytes were modified.",
            ), 409
        words = list(struct.unpack("<16384I", raw))
        return jsonify(
            ok=True,
            designId="38c5f121d62f43c89c86735b6c6f904e",
            profile="ascending",
            revisionId="d6235fc85c821778f30bdce6eddcacbf2bcb29cae3453269312027cfa6039594",
            imageHash=expected_sha,
            configurationHash=expected_cfg_sha,
            slotCount=64,
            pocketSlot=4,
            pocketHeapStart=24,
            pocketHeapWords=78,
            words=words,
        )

    app.add_url_rule(
        "/api/hp35/pocket-baseline", "hp35_pocket_baseline",
        get_hp35_pocket_baseline, methods=["GET"])
    app.add_url_rule(
        "/api/hp35/genesis-pocket-install", "hp35_genesis_pocket_install",
        queue_hp35_pocket_install, methods=["POST"])
    app.add_url_rule(
        "/api/namespace-image/genesis-install", "genesis_image_install",
        lambda: queue("install"), methods=["POST"])
    app.add_url_rule(
        "/api/namespace-image/genesis-start", "genesis_image_start",
        lambda: queue("start"), methods=["POST"])
    app.add_url_rule(
        "/api/namespace-image/genesis-restart", "genesis_image_restart",
        lambda: queue("restart"), methods=["POST"])

    def queue_lazy():
        ok, error = backend._wukong_control_auth()
        if not ok:
            return error
        data = request.get_json(silent=True)
        if (not isinstance(data, dict) or
                data.get("genesis_approved") is not True or
                data.get("native_receiver_armed") is not True):
            return jsonify(ok=False, queued=False, error=(
                "Explicit approval and operator confirmation of native receiver "
                "arming are required. No Lazy command was queued.")), 400
        try:
            if "lazy_packet_base64" in data:
                raise ValueError("Lazy delivery uses only the packet reviewed at image install")
            epoch = data.get("genesis_epoch")
            if type(epoch) is not int or not 1 <= epoch <= 0xffffffff:
                raise ValueError("Lazy delivery requires the selected RUNNING image epoch")
            image_digest = data.get("image_sha256")
            packet_digest = data.get("lazy_packet_sha256")
            if not isinstance(image_digest, str) or not re.fullmatch(
                    r"[0-9a-f]{64}", image_digest):
                raise ValueError("Select the exact running Genesis image digest")
            if not isinstance(packet_digest, str) or not re.fullmatch(
                    r"[0-9a-f]{64}", packet_digest):
                raise ValueError("Select the exact reviewed Lazy packet digest")
        except (TypeError, ValueError) as exc:
            return jsonify(ok=False, queued=False, error=str(exc)), 400

        with backend._wukong_command_lock:
            running = backend._wukong_genesis_running
            if (not running or running.get("epoch") != epoch or
                    running["prepared"]["artifact_sha256"] != image_digest):
                return jsonify(ok=False, queued=False, error=(
                    "The selected Genesis image is not the exact admitted RUNNING image")), 409
            if (not running.get("lazy_packet") or
                    running.get("lazy_packet_sha256") != packet_digest):
                return jsonify(ok=False, queued=False, error=(
                    "Lazy packet does not match the packet approved with this image")), 409
            target, target_error = backend._wukong_target_error(data)
            if target_error:
                return backend._wukong_target_rejection(target_error)
            if running["target"] != target:
                return jsonify(ok=False, queued=False, error=(
                    "The selected board session differs from the RUNNING image")), 409
            if backend._wukong_pending_cmd is not None:
                return jsonify(ok=False, queued=False, error=(
                    "Another hardware command is pending")), 409
            with backend._upload_in_flight_lock:
                if backend._upload_in_flight:
                    return jsonify(ok=False, queued=False, error=(
                        "Another hardware operation is in progress")), 409
                backend._upload_in_flight = True
            backend._wukong_cmd_id += 1
            command_id = backend._wukong_cmd_id
            packet = running["lazy_packet"]
            packet_digest = running["lazy_packet_sha256"]
            identity = f"{PROTOCOL}:lazy:{packet_digest}"
            packet_fields = dict(
                artifact_sha256=packet_digest, artifact_size=len(packet),
                artifact_identity=identity)
            command = dict(
                cmd="u", protocol=PROTOCOL, action="lazy", id=command_id,
                data=base64.b64encode(packet).decode("ascii"),
                genesis_epoch=epoch, genesis_image_sha256=image_digest,
                lazy_packet_sha256=packet_digest,
                **target, target_device_uid=target["device_uid"],
                target_session_id=target["bridge_session"], **packet_fields)
            backend._wukong_cmd_delivery = dict(
                id=command_id, cmd="u", protocol=PROTOCOL, action="lazy",
                queued_ts=time.time(), consumed_ts=None, write_ok=None,
                write_error="", write_ts=None, **packet_fields,
                native_receiver_armed=True,
                arming_confirmation="operator-attestation",
                genesis_epoch=epoch, genesis_image_sha256=image_digest,
                lazy_packet_sha256=packet_digest,
                target_device_uid=target["device_uid"],
                target_session_id=target["bridge_session"])
            backend._wukong_genesis_pending = dict(
                running, id=command_id, action="lazy",
                lazy_packet_sha256=packet_digest, target=target)
            backend._wukong_pending_cmd = command
            backend._wukong_genesis_last_lazy_receipt = None
            with backend._wukong_upload_ack_lock:
                backend._wukong_upload_ack = {}
        return jsonify(ok=True, queued=True, id=command_id, action="lazy",
                       genesis_epoch=epoch, image_sha256=image_digest,
                       lazy_packet_sha256=packet_digest)

    app.add_url_rule(
        "/api/namespace-image/genesis-lazy", "genesis_image_lazy",
        queue_lazy, methods=["POST"])

    def queue_query():
        """Queue one explicit read-only Genesis QUERY without changing image state."""
        ok, error = backend._wukong_control_auth()
        if not ok:
            return error
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(ok=False, queued=False, error=(
                "Genesis status query requires a JSON object with the selected board target.")), 400
        if any(key in data for key in (
                "source_image_base64", "lazy_packet_base64", "data",
                "namespace_base", "system_slot", "sr_slot")):
            return jsonify(ok=False, queued=False, error=(
                "Genesis status query is read-only and must not include image or packet fields.")), 400
        with backend._wukong_command_lock:
            target, error = backend._wukong_target_error(data)
            if error:
                return backend._wukong_target_rejection(error)
            if backend._wukong_pending_cmd is not None:
                return jsonify(ok=False, queued=False, error="Another hardware command is pending"), 409
            with backend._upload_in_flight_lock:
                if backend._upload_in_flight:
                    return jsonify(ok=False, queued=False, error="Another hardware operation is in progress"), 409
                backend._upload_in_flight = True
            backend._wukong_cmd_id += 1
            command_id = backend._wukong_cmd_id
            identity = dict(
                artifact_sha256="", artifact_size=0,
                artifact_identity=f"{PROTOCOL}:query")
            command = dict(
                cmd="u", protocol=PROTOCOL, action="query", id=command_id,
                **target, **identity,
                target_device_uid=target["device_uid"],
                target_session_id=target["bridge_session"])
            backend._wukong_cmd_delivery = dict(
                id=command_id, cmd="u", protocol=PROTOCOL, action="query",
                queued_ts=time.time(), consumed_ts=None, write_ok=None,
                write_error="", write_ts=None, **identity,
                target_device_uid=target["device_uid"],
                target_session_id=target["bridge_session"])
            backend._wukong_genesis_pending = dict(
                id=command_id, action="query", target=target)
            backend._wukong_pending_cmd = command
            with backend._wukong_upload_ack_lock:
                backend._wukong_upload_ack = {}
        return jsonify(ok=True, queued=True, id=command_id, action="query", **identity)

    app.add_url_rule(
        "/api/namespace-image/genesis-query", "genesis_image_query",
        queue_query, methods=["POST"])

    def queue_inspect():
        """Queue one explicit read-only Genesis INSPECT for live RAM header readback."""
        ok, error = backend._wukong_control_auth()
        if not ok:
            return error
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(ok=False, queued=False, error=(
                "Genesis header inspection requires a JSON object with the selected board target.")), 400
        if any(key in data for key in (
                "source_image_base64", "lazy_packet_base64", "data",
                "namespace_base", "system_slot", "sr_slot")):
            return jsonify(ok=False, queued=False, error=(
                "Genesis header inspection is read-only and must not include image or packet fields.")), 400
        with backend._wukong_command_lock:
            target, error = backend._wukong_target_error(data)
            if error:
                return backend._wukong_target_rejection(error)
            if backend._wukong_pending_cmd is not None:
                return jsonify(ok=False, queued=False, error="Another hardware command is pending"), 409
            with backend._upload_in_flight_lock:
                if backend._upload_in_flight:
                    return jsonify(ok=False, queued=False, error="Another hardware operation is in progress"), 409
                backend._upload_in_flight = True
            backend._wukong_cmd_id += 1
            command_id = backend._wukong_cmd_id
            identity = dict(
                artifact_sha256="", artifact_size=0,
                artifact_identity=f"{PROTOCOL}:inspect")
            command = dict(
                cmd="u", protocol=PROTOCOL, action="inspect", id=command_id,
                **target, **identity,
                target_device_uid=target["device_uid"],
                target_session_id=target["bridge_session"])
            backend._wukong_cmd_delivery = dict(
                id=command_id, cmd="u", protocol=PROTOCOL, action="inspect",
                queued_ts=time.time(), consumed_ts=None, write_ok=None,
                write_error="", write_ts=None, **identity,
                target_device_uid=target["device_uid"],
                target_session_id=target["bridge_session"])
            backend._wukong_genesis_pending = dict(
                id=command_id, action="inspect", target=target)
            backend._wukong_pending_cmd = command
            with backend._wukong_upload_ack_lock:
                backend._wukong_upload_ack = {}
        return jsonify(ok=True, queued=True, id=command_id, action="inspect", **identity)

    app.add_url_rule(
        "/api/namespace-image/genesis-inspect", "genesis_image_inspect",
        queue_inspect, methods=["POST"])

    def fpga_memory_condition():
        from server.fpga_memory_condition import build_fpga_memory_condition
        return jsonify(build_fpga_memory_condition(backend))

    app.add_url_rule(
        "/hardware/wukong/memory-condition", "wukong_memory_condition_get",
        fpga_memory_condition, methods=["GET"])


def acknowledge(backend, data, delivery):
    """Called under the existing command lock after its exact correlation."""
    if delivery.get("protocol") != PROTOCOL:
        return {}
    pending = backend._wukong_genesis_pending
    action = delivery["action"]
    if (type(data.get("id")) is not int or data["id"] != delivery.get("id") or
            data.get("target_device_uid") != delivery.get("target_device_uid") or
            data.get("session_id") != delivery.get("target_session_id") or
            data.get("artifact_sha256") != delivery.get("artifact_sha256") or
            type(data.get("artifact_size")) is not int or
            data["artifact_size"] != delivery.get("artifact_size") or
            data.get("artifact_identity") != delivery.get("artifact_identity")):
        raise ValueError("Genesis acknowledgement command, board, session, or packet identity mismatch")
    expected = "ready" if action == "install" else "running"
    state, epoch = data.get("genesis_state"), data.get("genesis_epoch")
    hard_fault = data.get("genesis_hard_fault")
    if hard_fault is not None and type(hard_fault) is not bool:
        raise ValueError("Genesis acknowledgement Hard Fault flag must be a boolean")
    if data.get("ok") and hard_fault is True and state != "running":
        raise ValueError("Genesis acknowledgement lacks matching FPGA lifecycle evidence")
    if type(data.get("ok")) is not bool:
        raise ValueError("Genesis acknowledgement requires a boolean result")
    if action not in ("install", "start", "lazy", "query", "inspect"):
        raise ValueError("Unsupported Genesis acknowledgement action")
    if (not pending or pending["id"] != delivery["id"] or
            pending.get("action") != action or
            pending.get("target") != {
                "device_uid": delivery.get("target_device_uid"),
                "bridge_session": delivery.get("target_session_id")}):
        raise ValueError("Genesis acknowledgement does not match the pending operation")
    if action == "inspect":
        if data.get("ok"):
            live_header = data.get("genesis_live_header")
            if (state not in _QUERY_LIFECYCLE_STATES or
                    type(epoch) is not int or not 0 <= epoch <= 0xffffffff or
                    not isinstance(live_header, dict)):
                raise ValueError("Genesis inspect acknowledgement lacks matching FPGA header evidence")
            backend._wukong_genesis_pending = None
            backend._wukong_genesis_last_inspect = dict(
                id=delivery["id"], target=pending["target"],
                state=state, epoch=epoch, hard_fault=bool(hard_fault),
                live_header=live_header, received_ts=time.time())
            ready = backend._wukong_genesis_ready
            if ready and ready.get("target") == pending["target"]:
                if state != "ready" or ready.get("epoch") != epoch:
                    backend._wukong_genesis_ready = None
            running = backend._wukong_genesis_running
            if running and running.get("target") == pending["target"]:
                if state == "running" and running.get("epoch") == epoch:
                    backend._wukong_genesis_running = dict(
                        running, hard_fault=bool(hard_fault))
                else:
                    backend._wukong_genesis_running = None
            return dict(
                genesis_action="inspect", genesis_state=state,
                genesis_epoch=epoch, genesis_hard_fault=bool(hard_fault),
                genesis_live_header=live_header)
        backend._wukong_genesis_pending = None
        return dict(
            genesis_action="inspect", genesis_state="unconfirmed",
            genesis_epoch=None)
    if action == "query":
        if data.get("ok"):
            if (state not in _QUERY_LIFECYCLE_STATES or
                    type(epoch) is not int or not 0 <= epoch <= 0xffffffff):
                raise ValueError("Genesis acknowledgement lacks matching FPGA lifecycle evidence")
            backend._wukong_genesis_pending = None
            backend._wukong_genesis_last_query = dict(
                id=delivery["id"], target=pending["target"],
                state=state, epoch=epoch, hard_fault=bool(hard_fault),
                received_ts=time.time())
            ready = backend._wukong_genesis_ready
            if ready and ready.get("target") == pending["target"]:
                if state != "ready" or ready.get("epoch") != epoch:
                    backend._wukong_genesis_ready = None
            running = backend._wukong_genesis_running
            if running and running.get("target") == pending["target"]:
                if state == "running" and running.get("epoch") == epoch:
                    backend._wukong_genesis_running = dict(
                        running, hard_fault=bool(hard_fault))
                else:
                    backend._wukong_genesis_running = None
            return dict(
                genesis_action="query", genesis_state=state,
                genesis_epoch=epoch, genesis_hard_fault=bool(hard_fault))
        backend._wukong_genesis_pending = None
        return dict(
            genesis_action="query", genesis_state="unconfirmed",
            genesis_epoch=None)
    if data.get("ok") and (
            state != expected or type(epoch) is not int or
            not 1 <= epoch <= 0xffffffff):
        raise ValueError("Genesis acknowledgement lacks matching FPGA lifecycle evidence")
    if data.get("ok") and action == "start" and epoch != pending["epoch"]:
        raise ValueError("START acknowledgement does not match the READY image epoch")
    dest_byte = data.get("genesis_destination_byte")
    dest_words = data.get("genesis_destination_words")
    if data.get("ok") and action == "lazy":
        if (epoch != pending["epoch"] or
                data.get("genesis_lazy") != "ram-verified" or
                data.get("genesis_packet_sha256") != pending["lazy_packet_sha256"] or
                data.get("genesis_image_sha256") !=
                pending["prepared"]["artifact_sha256"] or
                pending["lazy_packet_sha256"] != delivery.get("lazy_packet_sha256")):
            raise ValueError("Lazy receipt does not confirm matching RUNNING epoch and packet RAM verification")
        if dest_byte is not None and (type(dest_byte) is not int or dest_byte < 0 or dest_byte % 4):
            raise ValueError("Lazy receipt destination_byte must be a word-aligned integer")
        if dest_words is not None and (type(dest_words) is not int or dest_words <= 0):
            raise ValueError("Lazy receipt destination_words must be a positive integer")
    backend._wukong_genesis_pending = None
    backend._wukong_genesis_ready = None
    if action == "install":
        backend._wukong_genesis_running = None
        if data.get("ok"):
            backend._wukong_genesis_ready = dict(pending, epoch=epoch)
            backend._wukong_genesis_selected = dict(pending, epoch=epoch)
    elif action == "start":
        backend._wukong_genesis_running = (
            dict(pending, epoch=epoch, hard_fault=bool(hard_fault))
            if data.get("ok") else None)
    elif action == "lazy" and data.get("ok"):
        # The Lazy transfer changes RAM contents, not the admitted RUNNING image.
        backend._wukong_genesis_running = dict(
            pending, hard_fault=bool(hard_fault or pending.get("hard_fault")))
        receipt_record = dict(
            action="lazy",
            command_id=delivery["id"], device_uid=delivery["target_device_uid"],
            bridge_session=delivery["target_session_id"], epoch=epoch,
            image_sha256=pending["prepared"]["artifact_sha256"],
            lazy_packet_sha256=pending["lazy_packet_sha256"],
            arming_confirmation="operator-attestation",
            ram_verified=True, received_ts=time.time())
        if dest_byte is not None:
            receipt_record["destination_byte"] = dest_byte
        if dest_words is not None:
            receipt_record["destination_words"] = dest_words
        backend._wukong_genesis_last_lazy_receipt = receipt_record
    elif action == "lazy":
        # A correlated failed preflight/transfer means the previous RUNNING
        # claim can no longer authorize a retry without fresh install/START.
        backend._wukong_genesis_running = None
        backend._wukong_genesis_last_lazy_receipt = dict(
            action="lazy",
            command_id=delivery["id"], device_uid=delivery["target_device_uid"],
            bridge_session=delivery["target_session_id"], epoch=pending["epoch"],
            image_sha256=pending["prepared"]["artifact_sha256"],
            lazy_packet_sha256=pending["lazy_packet_sha256"],
            arming_confirmation="operator-attestation",
            ram_verified=False, error=str(data.get("error", ""))[:400],
            received_ts=time.time())
    return dict(genesis_action=action,
                genesis_state=state if data.get("ok") else "unconfirmed",
                genesis_epoch=epoch if data.get("ok") else None,
                **({"genesis_hard_fault": True} if data.get("ok") and hard_fault else {}),
                **({"genesis_lazy": "ram-verified",
                    "genesis_packet_sha256": pending["lazy_packet_sha256"],
                    "genesis_image_sha256": pending["prepared"]["artifact_sha256"]}
                   if data.get("ok") and action == "lazy" else {}))
