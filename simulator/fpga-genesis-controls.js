(function (root) {
  'use strict';
  var QUERY_STATES = ['idle', 'loading', 'verifying', 'ready', 'running', 'failed'];
  function create(io) {
    var active = false;
    async function waitForQuery(command, selected) {
      var deadline = Date.now() + 30000;
      while (Date.now() < deadline) {
        var s = await io.status(), t = s.physical_target || {};
        if (t.device_uid !== selected.target_device_uid ||
            t.session_id !== selected.target_session_id)
          throw new Error('Board or bridge session changed. No further command sent.');
        var ack = s.runtime_upload_ack || {}, delivery = s.command_delivery || {};
        if (ack.id === command.id) {
          if (!ack.ok) throw new Error(ack.error || 'Bridge reported a failed status query.');
          if (ack.artifact_identity !== 'genesis-framed-v1:query' ||
              ack.artifact_size !== 0 ||
              ack.target_device_uid !== selected.target_device_uid ||
              ack.session_id !== selected.target_session_id ||
              QUERY_STATES.indexOf(ack.genesis_state) < 0 ||
              !Number.isInteger(ack.genesis_epoch) || ack.genesis_epoch < 0 ||
              typeof ack.genesis_hard_fault !== 'boolean' ||
              (ack.genesis_hard_fault && ack.genesis_state !== 'running'))
            throw new Error('Board status acknowledgement does not match this query and session.');
          if (t.live && s.bridge_connected) return ack;
        } else if (delivery.id > command.id) {
          throw new Error('Another command replaced this operation. Its outcome is unconfirmed.');
        }
        await io.delay(500);
      }
      throw new Error('No matching board acknowledgement within 30 seconds. No automatic retry was sent.');
    }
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
      active = true;
      io.busy(true);
      var body = Object.assign({}, target, {
        genesis_approved: true, artifact_sha256: capabilities.image_sha256
      });
      try {
        if (restart) {
          io.note('RESTART — awaiting confirmation to replace RAM. No command sent.');
          if (!await io.confirm('Restart the retained image? This replaces board RAM, discards current execution, and starts its configured boot path. It does not flash the FPGA or automatically deliver a Lazy payload.')) {
            io.note('RESTART cancelled — no command sent.');
            return false;
          }
        }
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
    async function install(target, bundle) {
      if (active) return false;
      var body;
      try {
        if (!bundle || bundle.format !== 'church-genesis-image-bundle/v1' ||
            !/^[0-9a-f]{64}$/.test(bundle.artifact_sha256 || '') ||
            typeof bundle.source_image_base64 !== 'string' || !bundle.source_image_base64 ||
            !Number.isInteger(bundle.namespace_base) || bundle.namespace_base < 0 ||
            !Number.isInteger(bundle.system_slot) || bundle.system_slot < 0 ||
            !Number.isInteger(bundle.sr_slot) || bundle.sr_slot < 0)
          throw new Error('Choose a reviewed Genesis image bundle, not a bitstream or raw image.');
        body = Object.assign({}, target, {
          genesis_approved:true, artifact_sha256:bundle.artifact_sha256,
          source_image_base64:bundle.source_image_base64,
          namespace_base:bundle.namespace_base,
          system_slot:bundle.system_slot, sr_slot:bundle.sr_slot
        });
        if (bundle.lazy_packet_base64 !== undefined || bundle.lazy_packet_sha256 !== undefined) {
          if (typeof bundle.lazy_packet_base64 !== 'string' ||
              !/^[0-9a-f]{64}$/.test(bundle.lazy_packet_sha256 || ''))
            throw new Error('The bundled Lazy packet is incomplete.');
          body.lazy_packet_base64 = bundle.lazy_packet_base64;
          body.lazy_packet_sha256 = bundle.lazy_packet_sha256;
        }
      } catch (error) {
        io.note('INSTALL blocked — ' + error.message + ' No command sent.');
        return false;
      }
      var name = typeof bundle.name === 'string' ? bundle.name.slice(0,120) : 'the selected image';
      active = true;
      io.busy(true);
      try {
        io.note('INSTALL — awaiting confirmation for ' + name + '. No board command sent.');
        if (!await io.confirm('Install ' + name + '? This replaces board RAM and discards current execution. It does not flash the FPGA. Installation stops at READY; START is a separate action. A bundled Lazy packet is retained, not delivered.')) {
          io.note('INSTALL cancelled — no command sent.');
          return false;
        }
        var command = await io.post('/api/namespace-image/genesis-install',body);
        io.note('INSTALL — RAM image queued; waiting for matching READY evidence…');
        await waitFor(command,'ready',body,body.artifact_sha256);
        io.note('INSTALL confirmed — the selected image is READY. Click START to run its configured boot path. No START or Lazy delivery was sent.');
        return true;
      } catch (error) {
        io.note('INSTALL stopped — ' + error.message +
          ' No automatic retry, START, legacy reboot, or Lazy delivery was sent.');
        return false;
      } finally {
        active = false;
        io.busy(false);
      }
    }
    async function query(target) {
      if (active) return false;
      if (!target || !target.target_device_uid || !target.target_session_id) {
        io.note('CHECK STATUS blocked — no live identified board. No command sent.');
        return false;
      }
      active = true;
      io.busy(true);
      var body = {
        target_device_uid: target.target_device_uid,
        target_session_id: target.target_session_id
      };
      try {
        var command = await io.post('/api/namespace-image/genesis-query', body);
        io.note('CHECK STATUS — read-only QUERY queued; waiting for matching board reply…');
        var ack = await waitForQuery(command, body);
        io.note('CHECK STATUS confirmed — board is ' + ack.genesis_state.toUpperCase() +
          ' (epoch ' + ack.genesis_epoch + '), Hard Fault: ' +
          (ack.genesis_hard_fault ? 'latched' : 'none') +
          '. No image or execution state was changed.');
        return ack;
      } catch (error) {
        io.note('CHECK STATUS stopped — ' + error.message +
          ' No automatic retry or legacy debugger command was sent.');
        return false;
      } finally {
        active = false;
        io.busy(false);
      }
    }
    return {
      install: install,
      query: query,
      restart: function (target, capabilities) { return perform(target, capabilities, true); },
      start: function (target, capabilities) { return perform(target, capabilities, false); }
    };
  }
  if (typeof module === 'object' && module.exports) module.exports = {create: create};
  else root.GenesisControls = {create: create};
})(typeof window === 'undefined' ? this : window);
