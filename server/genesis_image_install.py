"""Explicit Genesis whole-image operations; legacy projection remains separate."""
import base64
import time

from flask import jsonify, request

from shared.genesis_image import PROTOCOL, image_metadata


def register(app, backend):
    backend._wukong_genesis_ready = None
    backend._wukong_genesis_pending = None

    def queue(action):
        ok, error = backend._wukong_control_auth()
        if not ok:
            return error
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or data.get("genesis_approved") is not True:
            return jsonify(ok=False, queued=False, error=(
                "Explicit Genesis approval is required. No hardware command was queued.")), 400
        try:
            if action == "install":
                raw = base64.b64decode(data.get("source_image_base64", ""), validate=True)
                if data.get("system_slot") is None or data.get("sr_slot") is None:
                    raise ValueError("Genesis requires selected SYSTEM and SR role slots")
                prepared = image_metadata(
                    raw, namespace_base=data.get("namespace_base", 0),
                    system_slot=data["system_slot"], sr_slot=data["sr_slot"])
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
            if claimed != prepared["artifact_sha256"]:
                raise ValueError("Select the exact image digest for this Genesis command")
        except (ValueError, TypeError, KeyError) as exc:
            return jsonify(ok=False, queued=False, error=str(exc)), 400
        with backend._wukong_command_lock:
            target, error = backend._wukong_target_error(data)
            if error:
                return backend._wukong_target_rejection(error)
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
            backend._wukong_genesis_pending = dict(
                id=command_id, raw=raw, prepared=prepared, target=target,
                action=action)
            backend._wukong_pending_cmd = command
        return jsonify(ok=True, queued=True, id=command_id, action=action, **identity)

    app.add_url_rule(
        "/api/namespace-image/genesis-install", "genesis_image_install",
        lambda: queue("install"), methods=["POST"])
    app.add_url_rule(
        "/api/namespace-image/genesis-start", "genesis_image_start",
        lambda: queue("start"), methods=["POST"])


def acknowledge(backend, data, delivery):
    """Called under the existing command lock after its exact correlation."""
    if delivery.get("protocol") != PROTOCOL:
        return {}
    pending = backend._wukong_genesis_pending
    action = delivery["action"]
    expected = "ready" if action == "install" else "running"
    state, epoch = data.get("genesis_state"), data.get("genesis_epoch")
    if data.get("ok") and (
            not pending or pending["id"] != delivery["id"] or
            state != expected or type(epoch) is not int or
            not 1 <= epoch <= 0xffffffff):
        raise ValueError("Genesis acknowledgement lacks matching FPGA lifecycle evidence")
    backend._wukong_genesis_pending = None
    backend._wukong_genesis_ready = None
    if data.get("ok") and action == "install":
        backend._wukong_genesis_ready = dict(pending, epoch=epoch)
    return dict(genesis_state=state if data.get("ok") else "unconfirmed",
                genesis_epoch=epoch if data.get("ok") else None)
