(function (root) {
  'use strict';
  function create(io) {
    var active = false;
    async function waitFor(command, state, selected, digest, epoch) {
      var deadline = Date.now() + 150000;
      while (Date.now() < deadline) {
        var s = await io.status(), t = s.physical_target || {};
        // An upload can temporarily outlast heartbeat freshness; identity may not change.
        if (t.device_uid !== selected.target_device_uid ||
            t.session_id !== selected.target_session_id)
          throw new Error('Board or bridge session changed. No further command sent.');
        var ack = s.runtime_upload_ack || {}, delivery = s.command_delivery || {};
        if (ack.id === command.id) {
          if (!ack.ok) throw new Error(ack.error || 'Bridge reported a failed operation.');
          if (ack.genesis_state !== state || ack.artifact_sha256 !== digest ||
              ack.target_device_uid !== selected.target_device_uid ||
              ack.session_id !== selected.target_session_id ||
              !Number.isInteger(ack.genesis_epoch) || ack.genesis_epoch < 1 ||
              (epoch != null && ack.genesis_epoch !== epoch))
            throw new Error('Board acknowledgement does not match this image and operation.');
          if (t.live && s.bridge_connected) return ack;
        } else if (delivery.id > command.id) {
          throw new Error('Another command replaced this operation. Its outcome is unconfirmed.');
        }
        await io.delay(500);
      }
      throw new Error('No matching board acknowledgement within 150 seconds. Do not retry before checking status.');
    }
    async function perform(target, capabilities, restart) {
      if (active) return false;
      if (!capabilities.image_sha256 || (restart && !capabilities.restart_available)) {
        io.note('RESTART unavailable — install the exact reviewed Genesis image first. No command sent.');
        return false;
      }
      if (restart && !io.confirm('Restart the retained image? This replaces board RAM, discards current execution, and starts its configured boot path. It does not flash the FPGA or automatically deliver a Lazy payload.'))
        return false;
      active = true;
      io.busy(true);
      var body = Object.assign({}, target, {
        genesis_approved: true, artifact_sha256: capabilities.image_sha256
      });
      try {
        var ready = null;
        if (restart) {
          var reload = await io.post('/api/namespace-image/genesis-restart', body);
          io.note('RESTART — RAM reload queued; waiting for matching READY evidence…');
          ready = await waitFor(reload, 'ready', body, body.artifact_sha256);
          io.note('RESTART — image READY; sending separate START…');
        }
        var start = await io.post('/api/namespace-image/genesis-start', body);
        await waitFor(start, 'running', body, body.artifact_sha256,
                      ready ? ready.genesis_epoch : null);
        io.note((restart ? 'RESTART' : 'START') +
          ' confirmed — the matching image is RUNNING. Watch native UART output; a boot banner is not guaranteed. No Lazy payload was sent.');
        return true;
      } catch (error) {
        io.note((restart ? 'RESTART' : 'START') + ' stopped — ' + error.message +
          ' No automatic retry, legacy reboot, or Lazy delivery was sent.');
        return false;
      } finally {
        active = false;
        io.busy(false);
      }
    }
    return {
      restart: function (target, capabilities) { return perform(target, capabilities, true); },
      start: function (target, capabilities) { return perform(target, capabilities, false); }
    };
  }
  if (typeof module === 'object' && module.exports) module.exports = {create: create};
  else root.GenesisControls = {create: create};
})(typeof window === 'undefined' ? this : window);
