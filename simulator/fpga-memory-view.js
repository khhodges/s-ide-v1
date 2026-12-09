/* Live FPGA Memory Condition view.
 *
 * When the Wukong FPGA is connected on refresh/reload (and no explicit URL
 * hash view was requested), this view becomes the default view and renders
 * the exact correlated Genesis memory condition: 1 or 2 Namespaces and any
 * confirmed Lazy Load at their exact memory locations.
 *
 * When the board is connected without a correlated Genesis install in this
 * server session, it explicitly reports "unconfirmed" rather than guessing
 * or substituting simulator memory.
 */
(function (root) {
    'use strict';

    const VIEW_ID = 'fpga-memory';
    const ENDPOINT = '/hardware/wukong/memory-condition';
    const INSPECT_ENDPOINT = '/api/namespace-image/genesis-inspect';
    let _pollTimer = null;
    let _autoRefresh = true;
    let _lastData = null;
    let _inspecting = false;
    let _inspectNotice = null;

    function esc(value) {
        return String(value == null ? '' : value)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;');
    }

    function hex(n, width) {
        if (n == null || !Number.isFinite(Number(n))) return '—';
        return '0x' + (Number(n) >>> 0).toString(16).toUpperCase().padStart(width || 4, '0');
    }

    function fmtBytes(n) {
        if (n == null || !Number.isFinite(Number(n))) return '—';
        if (n >= 1024 && n % 1024 === 0) return (n / 1024) + ' KiB';
        return n.toLocaleString() + ' B';
    }

    function shortHash(h) {
        if (!h || typeof h !== 'string') return '—';
        return h.length > 16 ? h.slice(0, 12) + '…' : h;
    }

    function isGenesisConnected(data) {
        if (!data || data.connected !== true) return false;
        const bridge = data.bridge || {};
        const controls = data.hardware_controls || {};
        return bridge.protocol === 'genesis-framed-v1' || controls.mode === 'genesis';
    }

    function resolveHardFault(data) {
        const controls = (data && data.hardware_controls) || {};
        const lastInspect = controls.last_inspect || {};
        return Boolean(data && (data.hard_fault || controls.hard_fault || lastInspect.hard_fault));
    }

    function inspectHeaders() {
        const headers = { 'Content-Type': 'application/json' };
        try {
            const token = (typeof sessionStorage !== 'undefined' && sessionStorage.getItem('ba_build_token'))
                || (typeof localStorage !== 'undefined' && localStorage.getItem('ba_build_token'))
                || '';
            if (token) headers.Authorization = 'Bearer ' + token;
        } catch (_) {}
        return headers;
    }

    function renderLiveHeaderCard(data) {
        const lh = data && data.live_header && typeof data.live_header === 'object' ? data.live_header : null;
        if (!lh) return '';

        const hardFault = resolveHardFault(data);
        const hfPill = hardFault
            ? '<span class="fmv-pill fmv-pill-bad">Hard Fault: LATCHED</span>'
            : '<span class="fmv-pill fmv-pill-ok">Hard Fault: None</span>';

        let nshBadge = '<span class="fmv-tag fmv-tag-slate">NO BOUND HEADER</span>';
        if (lh.binding_valid && lh.header_tag_valid) {
            nshBadge = '<span class="fmv-tag fmv-tag-green">NSH2 VALID</span>';
        } else if (lh.binding_valid) {
            nshBadge = '<span class="fmv-tag fmv-tag-gold">TAG INVALID</span>';
        }

        const rootBaseText = lh.binding_valid ? hex(lh.root_base, 5) : '— (unbound)';
        const rootSizeWords = lh.total_words;
        const rootSizeBytes = lh.total_bytes != null
            ? lh.total_bytes
            : (rootSizeWords != null ? rootSizeWords * 4 : null);
        const rootSizeText = rootSizeWords != null
            ? `${Number(rootSizeWords).toLocaleString()} words (${fmtBytes(rootSizeBytes)})`
            : '—';
        const rootSlotsText = lh.slots != null ? String(lh.slots) : '—';
        const bootEntryText = lh.boot_entry_byte != null
            ? `${hex(lh.boot_entry_byte, 5)} (word ${hex(Math.floor(lh.boot_entry_byte / 4), 4)})`
            : '—';
        const tableOffsetText = lh.table_offset_words != null
            ? `${Number(lh.table_offset_words).toLocaleString()} words (${hex(lh.table_offset_words, 4)})`
            : '—';

        let drxText = 'None recorded';
        if (lh.lazy_verified && lh.last_lazy_base != null) {
            const lazyWords = lh.last_lazy_words != null ? Number(lh.last_lazy_words) : 0;
            const lazyBytes = lh.last_lazy_bytes != null ? Number(lh.last_lazy_bytes) : lazyWords * 4;
            const slotPrefix = lh.last_lazy_slot != null ? `Slot ${lh.last_lazy_slot} · ` : '';
            const rangeText = lazyBytes > 0
                ? `${hex(lh.last_lazy_base, 5)} – ${hex(lh.last_lazy_base + lazyBytes - 1, 5)}`
                : hex(lh.last_lazy_base, 5);
            const sizeSuffix = lazyWords > 0
                ? ` (${lazyWords.toLocaleString()} w · ${fmtBytes(lazyBytes)})`
                : '';
            drxText = `${slotPrefix}${rangeText}${sizeSuffix}`;
        }

        const custodyText = lh.receiver_owned ? 'Owned (armed)' : 'Released';
        const lifecycleText = String(data.lifecycle || 'unconfirmed').toUpperCase();
        const epochText = data.epoch != null ? String(data.epoch) : '—';
        const liveOnlyNotice = data.condition === 'live_header_only'
            ? `
                <div class="fmv-notice fmv-notice-info" style="margin-top:0.75rem;">
                    <strong>Live RAM Header Only (As Found)</strong>
                    ${data.reason ? `<p style="margin:0.35rem 0 0;">${esc(data.reason)}</p>` : ''}
                    <p style="margin:0.35rem 0 0;color:#cbd5e1;font-size:0.8rem;">
                        Read-only UART inspection reports the live NSH2 header without modifying board RAM or reinstalling.
                        Install a reviewed Genesis image through <strong>Development Image</strong> for full 128 KiB slot and region mapping.
                    </p>
                </div>
            `
            : '';

        return `
            <div class="fmv-card" id="fmvLiveHeaderCard">
                <div class="fmv-card-head">
                    <h3>Live FPGA RAM Header (UART Readback) ${nshBadge}</h3>
                    ${hfPill}
                </div>
                <div class="fmv-meta-grid">
                    <div><span class="fmv-k">Lifecycle</span><span class="fmv-v fmv-mono">${esc(lifecycleText)}</span></div>
                    <div><span class="fmv-k">Epoch</span><span class="fmv-v fmv-mono">${esc(epochText)}</span></div>
                    <div><span class="fmv-k">Hard Fault</span><span class="fmv-v fmv-mono">${hardFault ? 'Latched' : 'None'}</span></div>
                    <div><span class="fmv-k">NSH2 Root Base</span><span class="fmv-v fmv-mono">${esc(rootBaseText)}</span></div>
                    <div><span class="fmv-k">Root Size</span><span class="fmv-v fmv-mono">${esc(rootSizeText)}</span></div>
                    <div><span class="fmv-k">Root Slots</span><span class="fmv-v fmv-mono">${esc(rootSlotsText)}</span></div>
                    <div><span class="fmv-k">Boot Entry</span><span class="fmv-v fmv-mono">${esc(bootEntryText)}</span></div>
                    <div><span class="fmv-k">NS Table Offset</span><span class="fmv-v fmv-mono">${esc(tableOffsetText)}</span></div>
                    <div><span class="fmv-k">Last Verified DRX1</span><span class="fmv-v fmv-mono">${esc(drxText)}</span></div>
                    <div><span class="fmv-k">Receiver Custody</span><span class="fmv-v fmv-mono">${esc(custodyText)}</span></div>
                </div>
                ${liveOnlyNotice}
            </div>
        `;
    }

    function regionColor(kind) {
        switch (kind) {
            case 'ns-header':      return { bg: '#64748b', border: '#94a3b8', label: 'NS Header' };
            case 'thread':         return { bg: '#0ea5e9', border: '#38bdf8', label: 'Thread' };
            case 'lump':           return { bg: '#d4a843', border: '#f0c040', label: 'Resident LUMP' };
            case 'lazy-lump':      return { bg: '#16a34a', border: '#4ade80', label: 'Lazy Load (RAM-verified)' };
            case 'receive-window': return { bg: 'rgba(245,158,11,0.35)', border: '#fbbf24', label: 'Receive Window' };
            case 'ns-table':       return { bg: '#6366f1', border: '#818cf8', label: 'NS Table' };
            case 'data':           return { bg: '#8b5cf6', border: '#a78bfa', label: 'Data' };
            default:               return { bg: '#161b22', border: '#263042', label: 'Free RAM' };
        }
    }

    function renderMemoryBar(data) {
        const total = data.totalWords || 32768;
        const regions = Array.isArray(data.regions) ? data.regions : [];
        if (!regions.length) return '';

        const segs = regions.map(r => {
            const pct = Math.max(0.25, ((r.words || 0) / total) * 100);
            const c = regionColor(r.kind);
            const title = `${r.name}\n` +
                (r.namespaceIndex ? `Namespace ${r.namespaceIndex}` : 'Unallocated') +
                (r.slot != null ? ` · Slot ${r.slot}` : '') + `\n` +
                `Bytes: ${hex(r.startByte, 5)} – ${hex(r.endByte - 1, 5)} (${fmtBytes(r.bytes)})\n` +
                `Words: ${hex(r.startWord, 4)} – ${hex(r.endWord - 1, 4)} (${r.words} w)\n` +
                `Residency: ${r.residency}`;
            const dashed = r.kind === 'receive-window' ? 'border-style:dashed;' : '';
            return `<div class="fmv-seg" title="${esc(title)}" style="width:${pct.toFixed(4)}%;background:${c.bg};border-color:${c.border};${dashed}"></div>`;
        }).join('');

        const ticks = [
            { label: '0x00000 (0 KiB)', left: '0%' },
            { label: '0x08000 (32 KiB)', left: '25%' },
            { label: '0x10000 (64 KiB)', left: '50%' },
            { label: '0x18000 (96 KiB)', left: '75%' },
            { label: '0x1FFFF (128 KiB)', left: '100%' },
        ].map((t, i) => {
            const align = i === 0 ? 'translateX(0)' : i === 4 ? 'translateX(-100%)' : 'translateX(-50%)';
            return `<span class="fmv-tick" style="left:${t.left};transform:${align};">${t.label}</span>`;
        }).join('');

        const legendKinds = ['ns-header', 'thread', 'lump', 'lazy-lump', 'receive-window', 'ns-table', 'free'];
        const legend = legendKinds.map(k => {
            const c = regionColor(k);
            return `<span class="fmv-legend-item"><span class="fmv-swatch" style="background:${c.bg};border-color:${c.border};"></span>${c.label}</span>`;
        }).join('');

        return `
            <div class="fmv-card">
                <div class="fmv-card-head">
                    <h3>128 KiB Physical RAM Map (Exact Locations)</h3>
                    <span class="fmv-muted">${total.toLocaleString()} words · ${fmtBytes(data.totalBytes)}</span>
                </div>
                <div class="fmv-bar" role="img" aria-label="128 KiB FPGA physical memory map">${segs}</div>
                <div class="fmv-ticks">${ticks}</div>
                <div class="fmv-legend">${legend}</div>
            </div>
        `;
    }

    function renderLazyLoads(lazyLoads) {
        if (!Array.isArray(lazyLoads) || !lazyLoads.length) return '';
        const rows = lazyLoads.map(lz => {
            const badgeCls = lz.ramVerified ? 'fmv-pill-ok' : lz.status === 'failed' ? 'fmv-pill-bad' : 'fmv-pill-warn';
            const badgeText = lz.ramVerified
                ? 'RAM-verified in FPGA'
                : lz.status === 'failed'
                    ? 'Delivery failed'
                    : 'Retained at install — NOT yet delivered';
            const locText = lz.destinationByte != null
                ? `${hex(lz.destinationByte, 5)} – ${hex(lz.endByte - 1, 5)} (words ${hex(lz.destinationWord, 4)} – ${hex(lz.endWord - 1, 4)})`
                : 'Destination window not resolved in Namespace table';
            const hdrText = lz.lumpHeader
                ? `cw=${lz.lumpHeader.cw}, cc=${lz.lumpHeader.cc}, typ=${lz.lumpHeader.typ}`
                : '—';
            const compactBadge = lz.packaging === 'compact-runtime'
                ? '<span class="fmv-tag fmv-tag-teal">COMPACT RUNTIME</span>'
                : '';
            const prov = lz.provenance && typeof lz.provenance === 'object' ? lz.provenance : null;
            const provHtml = prov
                ? `<div><span class="fmv-k">Portable Original</span><span class="fmv-v fmv-mono" title="${esc(prov.portableBinarySha256 || '')}">${esc(prov.savedFilename || prov.name || '—')} (${esc(shortHash(prov.portableBinarySha256))})${prov.bytesSavedVsApiOnly > 0 ? ' · saved ' + esc(fmtBytes(prov.bytesSavedVsApiOnly)) : ''}</span></div>`
                : '';
            return `
                <div class="fmv-lazy-row">
                    <div class="fmv-lazy-top">
                        <div><strong>${esc(lz.name)}</strong> ${compactBadge}</div>
                        <span class="fmv-pill ${badgeCls}">${esc(badgeText)}</span>
                    </div>
                    <div class="fmv-meta-grid">
                        <div><span class="fmv-k">Target</span><span class="fmv-v">Namespace ${esc(lz.namespaceIndex || 1)} · Slot ${esc(lz.slot)}</span></div>
                        <div><span class="fmv-k">Exact Location</span><span class="fmv-v fmv-mono">${esc(locText)}</span></div>
                        <div><span class="fmv-k">Size</span><span class="fmv-v fmv-mono">${esc(lz.words)} words (${esc(fmtBytes(lz.bytes))})</span></div>
                        <div><span class="fmv-k">LUMP Header</span><span class="fmv-v fmv-mono">${esc(hdrText)}</span></div>
                        <div><span class="fmv-k">Packet SHA-256</span><span class="fmv-v fmv-mono" title="${esc(lz.packetSha256)}">${esc(shortHash(lz.packetSha256))}</span></div>
                        ${provHtml}
                        ${lz.epoch != null ? `<div><span class="fmv-k">Confirmed Epoch</span><span class="fmv-v fmv-mono">${esc(lz.epoch)}</span></div>` : ''}
                    </div>
                    ${lz.error ? `<div class="fmv-err">${esc(lz.error)}</div>` : ''}
                </div>
            `;
        }).join('');

        return `
            <div class="fmv-card">
                <div class="fmv-card-head">
                    <h3>Lazy Load (DRX1)</h3>
                    <span class="fmv-muted">${lazyLoads.length} packet${lazyLoads.length === 1 ? '' : 's'} tracked</span>
                </div>
                ${rows}
            </div>
        `;
    }

    function renderNamespaceCard(ns) {
        const entries = Array.isArray(ns.entries) ? ns.entries : [];
        const rowsHtml = entries.map(e => {
            const roleBadges = [
                e.isSystem ? '<span class="fmv-tag fmv-tag-gold">SYSTEM</span>' : '',
                e.isSR ? '<span class="fmv-tag fmv-tag-indigo">SR</span>' : '',
                e.kind === 'lazy-lump' ? '<span class="fmv-tag fmv-tag-green">LAZY</span>' : '',
                e.packaging === 'compact-runtime' ? '<span class="fmv-tag fmv-tag-teal">COMPACT</span>' : '',
                e.kind === 'mmio' ? '<span class="fmv-tag fmv-tag-slate">MMIO</span>' : '',
            ].filter(Boolean).join(' ');
            const prov = e.provenance && typeof e.provenance === 'object' ? e.provenance : null;
            const provSubline = prov
                ? `<div class="fmv-muted fmv-mono" style="font-size:0.7rem;margin-top:0.12rem;" title="Portable SHA-256: ${esc(prov.portableBinarySha256 || '')}">Portable: ${esc(prov.savedFilename || prov.name || '—')} (${esc(shortHash(prov.portableBinarySha256))})${prov.bytesSavedVsApiOnly > 0 ? ' · saved ' + esc(fmtBytes(prov.bytesSavedVsApiOnly)) : ''}</div>`
                : '';

            const byteRange = e.kind === 'mmio'
                ? hex(e.startByte, 8)
                : (e.startByte != null && e.endByte != null
                    ? `${hex(e.startByte, 5)} – ${hex(e.endByte - 1, 5)}`
                    : '—');
            const wordRange = (e.startWord != null && e.endWord != null)
                ? `${hex(e.startWord, 4)} – ${hex(e.endWord - 1, 4)}`
                : '—';
            const sizeText = e.words != null
                ? `${e.words.toLocaleString()} w (${fmtBytes(e.bytes)})`
                : '—';
            const sealBadge = e.sealValid
                ? '<span style="color:#4ade80;" title="V2 descriptor seal valid">✓</span>'
                : '<span style="color:#f87171;" title="Descriptor seal mismatch">✗</span>';

            return `
                <tr class="${e.kind === 'lazy-lump' ? 'fmv-row-lazy' : ''}">
                    <td class="fmv-mono">${esc(e.slot)}</td>
                    <td><strong>${esc(e.name)}</strong> ${roleBadges}${provSubline}</td>
                    <td>${esc(e.residency)}</td>
                    <td class="fmv-mono">${esc(byteRange)}</td>
                    <td class="fmv-mono">${esc(wordRange)}</td>
                    <td class="fmv-mono">${esc(sizeText)}</td>
                    <td class="fmv-mono" style="text-align:center;">${e.sequence != null ? esc(e.sequence) : '—'} ${sealBadge}</td>
                </tr>
            `;
        }).join('');

        return `
            <div class="fmv-card">
                <div class="fmv-card-head">
                    <h3>Namespace ${esc(ns.index)} — ${esc(ns.role)}</h3>
                    <span class="fmv-mono fmv-muted">
                        Bytes ${esc(hex(ns.baseByte, 5))}–${esc(hex(ns.endByte - 1, 5))} · ${esc(fmtBytes(ns.totalBytes))} · ${esc(ns.slotsTotal)} slots
                    </span>
                </div>
                <div class="fmv-meta-grid" style="margin-bottom:0.65rem;">
                    <div><span class="fmv-k">Boot Entry</span><span class="fmv-v fmv-mono">${esc(hex(ns.bootEntryByte, 5))} (word ${esc(hex(ns.bootEntryWord, 4))})</span></div>
                    <div><span class="fmv-k">NS Table</span><span class="fmv-v fmv-mono">${esc(hex(ns.tableStartByte, 5))} – ${esc(hex(ns.endByte - 1, 5))}</span></div>
                    <div><span class="fmv-k">Namespace ID</span><span class="fmv-v fmv-mono" title="${esc(ns.namespaceIdHex)}">${esc(shortHash(ns.namespaceIdHex))}</span></div>
                    <div><span class="fmv-k">Occupied Entries</span><span class="fmv-v">${entries.length}</span></div>
                </div>
                <div class="fmv-table-wrap">
                    <table class="fmv-table">
                        <thead>
                            <tr>
                                <th>Slot</th>
                                <th>Object / Role</th>
                                <th>Residency</th>
                                <th>Byte Address</th>
                                <th>Word Address</th>
                                <th>Size</th>
                                <th>Seq / Seal</th>
                            </tr>
                        </thead>
                        <tbody>${rowsHtml}</tbody>
                    </table>
                </div>
            </div>
        `;
    }

    function renderBody(data) {
        const host = document.getElementById('fpga-memory-body');
        if (!host) return;
        _lastData = data;

        const target = data.physical_target || {};
        const bridge = data.bridge || {};
        const controls = data.hardware_controls || {};
        const cond = data.condition || 'disconnected';
        const genesisConnected = isGenesisConnected(data);

        let pillCls = 'fmv-pill-muted';
        let pillLabel = 'Disconnected';
        if (cond === 'confirmed') {
            pillCls = 'fmv-pill-ok';
            pillLabel = `FPGA Connected · ${String(data.lifecycle || 'confirmed').toUpperCase()}`;
        } else if (cond === 'live_header_only') {
            pillCls = 'fmv-pill-info';
            pillLabel = `FPGA Connected · Live Header (${String(data.lifecycle || 'unconfirmed').toUpperCase()})`;
        } else if (cond === 'unconfirmed') {
            pillCls = 'fmv-pill-warn';
            pillLabel = 'FPGA Connected · Memory Unconfirmed';
        }

        const inspectDisabled = _inspecting || !target.device_uid || !target.session_id;
        const inspectBtnHtml = genesisConnected
            ? `<button type="button" id="fmvInspectBtn" class="btn btn-sm" onclick="FpgaMemoryView.inspectLiveHeader()" ${inspectDisabled ? 'disabled' : ''}>${_inspecting ? 'Inspecting…' : 'Inspect Live Header'}</button>`
            : '';

        const headerHtml = `
            <style>
                .fmv-wrap{max-width:1160px;margin:0 auto;padding:1rem 1rem 2rem;color:#e6edf3;font-family:system-ui,-apple-system,sans-serif;}
                .fmv-head{display:flex;flex-wrap:wrap;align-items:center;gap:0.75rem;justify-content:space-between;margin-bottom:0.85rem;}
                .fmv-title{display:flex;align-items:center;gap:0.65rem;flex-wrap:wrap;}
                .fmv-title h2{margin:0;color:#d4a843;font-size:1.2rem;}
                .fmv-actions{display:flex;align-items:center;gap:0.5rem;flex-wrap:wrap;}
                .fmv-pill{display:inline-flex;align-items:center;gap:0.35rem;padding:0.2rem 0.6rem;border-radius:999px;font-size:0.76rem;font-weight:600;border:1px solid transparent;}
                .fmv-pill-ok{background:rgba(34,197,94,0.16);color:#4ade80;border-color:rgba(34,197,94,0.4);}
                .fmv-pill-info{background:rgba(14,165,233,0.16);color:#38bdf8;border-color:rgba(14,165,233,0.4);}
                .fmv-pill-warn{background:rgba(245,158,11,0.16);color:#fbbf24;border-color:rgba(245,158,11,0.4);}
                .fmv-pill-bad{background:rgba(248,113,113,0.16);color:#f87171;border-color:rgba(248,113,113,0.4);}
                .fmv-pill-muted{background:rgba(148,163,184,0.14);color:#94a3b8;border-color:rgba(148,163,184,0.3);}
                .fmv-card{background:#111827;border:1px solid #263042;border-radius:10px;padding:0.9rem 1rem;margin-bottom:0.9rem;}
                .fmv-card-head{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:0.5rem;margin-bottom:0.6rem;}
                .fmv-card-head h3{margin:0;color:#f0c040;font-size:0.98rem;}
                .fmv-muted{color:#8b949e;font-size:0.78rem;}
                .fmv-mono{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:0.78rem;}
                .fmv-meta-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:0.5rem 0.9rem;}
                .fmv-k{display:block;font-size:0.69rem;color:#8b949e;text-transform:uppercase;letter-spacing:0.04em;}
                .fmv-v{display:block;font-size:0.82rem;color:#e6edf3;margin-top:0.1rem;word-break:break-all;}
                .fmv-bar{display:flex;width:100%;height:34px;border-radius:6px;overflow:hidden;border:1px solid #334155;background:#0d1117;}
                .fmv-seg{height:100%;box-sizing:border-box;border-right:1px solid;transition:filter 0.12s;}
                .fmv-seg:hover{filter:brightness(1.22);}
                .fmv-ticks{position:relative;height:18px;margin-top:4px;font-family:ui-monospace,monospace;font-size:0.68rem;color:#8b949e;}
                .fmv-tick{position:absolute;top:0;white-space:nowrap;}
                .fmv-legend{display:flex;flex-wrap:wrap;gap:0.65rem 1rem;margin-top:0.55rem;font-size:0.74rem;color:#cbd5e1;}
                .fmv-legend-item{display:inline-flex;align-items:center;gap:0.35rem;}
                .fmv-swatch{width:11px;height:11px;border-radius:3px;border:1px solid;display:inline-block;}
                .fmv-table-wrap{overflow-x:auto;}
                .fmv-table{width:100%;border-collapse:collapse;font-size:0.8rem;}
                .fmv-table th{text-align:left;padding:0.42rem 0.55rem;border-bottom:1px solid #263042;color:#94a3b8;font-size:0.72rem;text-transform:uppercase;letter-spacing:0.03em;}
                .fmv-table td{padding:0.42rem 0.55rem;border-bottom:1px solid #1e293b;vertical-align:middle;}
                .fmv-row-lazy{background:rgba(34,197,94,0.09);}
                .fmv-tag{display:inline-block;padding:0.05rem 0.35rem;border-radius:4px;font-size:0.65rem;font-weight:600;margin-left:0.25rem;vertical-align:middle;}
                .fmv-tag-gold{background:rgba(240,192,64,0.18);color:#fde68a;border:1px solid rgba(240,192,64,0.35);}
                .fmv-tag-indigo{background:rgba(99,102,241,0.18);color:#c7d2fe;border:1px solid rgba(99,102,241,0.35);}
                .fmv-tag-green{background:rgba(34,197,94,0.18);color:#86efac;border:1px solid rgba(34,197,94,0.4);}
                .fmv-tag-teal{background:rgba(20,184,166,0.18);color:#5eead4;border:1px solid rgba(20,184,166,0.4);}
                .fmv-tag-slate{background:rgba(148,163,184,0.16);color:#cbd5e1;border:1px solid rgba(148,163,184,0.35);}
                .fmv-lazy-row{padding:0.6rem 0.75rem;border-radius:7px;background:#0d1117;border:1px solid #263042;margin-bottom:0.5rem;}
                .fmv-lazy-top{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:0.5rem;margin-bottom:0.45rem;}
                .fmv-err{margin-top:0.45rem;color:#f87171;font-size:0.78rem;}
                .fmv-notice{border-left:3px solid #fbbf24;padding:0.75rem 0.9rem;background:rgba(245,158,11,0.08);border-radius:6px;line-height:1.45;font-size:0.86rem;}
                .fmv-notice-info{border-left-color:#38bdf8;background:rgba(14,165,233,0.09);}
                .fmv-notice-err{border-left-color:#f87171;background:rgba(248,113,113,0.1);}
                .fmv-notice-muted{border-left-color:#64748b;background:rgba(148,163,184,0.08);}
            </style>
            <div class="fmv-wrap">
                <div class="fmv-head">
                    <div class="fmv-title">
                        <h2>FPGA Memory Condition</h2>
                        <span class="fmv-pill ${pillCls}">${esc(pillLabel)}</span>
                    </div>
                    <div class="fmv-actions">
                        <label style="font-size:0.76rem;color:#94a3b8;display:inline-flex;align-items:center;gap:0.35rem;cursor:pointer;">
                            <input type="checkbox" id="fmvAutoRefreshToggle" ${_autoRefresh ? 'checked' : ''} onchange="FpgaMemoryView.setAutoRefresh(this.checked)">
                            Auto-refresh
                        </label>
                        ${inspectBtnHtml}
                        <button type="button" class="btn btn-primary btn-sm" onclick="FpgaMemoryView.render()">&#8635; Refresh</button>
                        <button type="button" class="btn btn-sm" onclick="DevelopmentImageView.show()">Development Image</button>
                        <button type="button" class="btn btn-sm" onclick="switchView('builder');if(typeof switchBuilderViewTab==='function')switchBuilderViewTab('ti60-connect')">Connect Wukong</button>
                    </div>
                </div>
        `;

        const inspectNoticeHtml = _inspectNotice
            ? `
                <div class="fmv-card" id="fmvInspectNotice">
                    <div class="fmv-notice ${_inspectNotice.level === 'error' ? 'fmv-notice-err' : 'fmv-notice-info'}">
                        ${esc(_inspectNotice.text)}
                    </div>
                </div>
            `
            : '';

        const nsFoundNote = cond === 'confirmed'
            ? ' (exact image bytes)'
            : cond === 'live_header_only'
                ? ' (live NSH2 header)'
                : '';

        const summaryHtml = `
            <div class="fmv-card">
                <div class="fmv-meta-grid">
                    <div><span class="fmv-k">Board Target</span><span class="fmv-v fmv-mono">${esc(target.device_uid || '—')}</span></div>
                    <div><span class="fmv-k">Bridge Session</span><span class="fmv-v fmv-mono">${esc(shortHash(target.session_id))}</span></div>
                    <div><span class="fmv-k">Protocol / Port</span><span class="fmv-v fmv-mono">${esc(bridge.protocol || controls.mode || '—')}${bridge.serial_port ? ' · ' + esc(bridge.serial_port) : ''}</span></div>
                    <div><span class="fmv-k">Lifecycle / Epoch</span><span class="fmv-v fmv-mono">${esc(data.lifecycle || '—')}${data.epoch != null ? ' · epoch ' + esc(data.epoch) : ''}</span></div>
                    <div><span class="fmv-k">Namespaces Found</span><span class="fmv-v"><strong>${esc(data.namespaceCount || 0)}</strong>${nsFoundNote}</span></div>
                    <div><span class="fmv-k">Image SHA-256</span><span class="fmv-v fmv-mono" title="${esc(data.image_sha256 || '')}">${esc(shortHash(data.image_sha256))}</span></div>
                </div>
            </div>
        `;

        let bodyHtml = '';
        if (cond === 'confirmed') {
            if (data.live_header && typeof data.live_header === 'object') {
                bodyHtml += renderLiveHeaderCard(data);
            }
            bodyHtml += renderMemoryBar(data);
            bodyHtml += renderLazyLoads(data.lazyLoads);
            const namespaces = Array.isArray(data.namespaces) ? data.namespaces : [];
            bodyHtml += namespaces.map(renderNamespaceCard).join('');
        } else if (cond === 'live_header_only') {
            bodyHtml += renderLiveHeaderCard(data);
        } else if (cond === 'unconfirmed') {
            bodyHtml += `
                <div class="fmv-card">
                    <div class="fmv-notice">
                        <strong>FPGA Connected — Memory Condition Unconfirmed</strong>
                        <p style="margin:0.4rem 0 0;">${esc(data.reason)}</p>
                        <p style="margin:0.45rem 0 0;color:#cbd5e1;font-size:0.8rem;">
                            No simulator memory or saved design has been substituted here.${genesisConnected ? ' Click <strong>Inspect Live Header</strong> to read the board\'s live RAM header without reinstalling, or install' : ' Install'} a reviewed Genesis image
                            through <strong>Development Image</strong> to establish correlated memory visibility for this session.
                        </p>
                    </div>
                </div>
            `;
        } else {
            bodyHtml += `
                <div class="fmv-card">
                    <div class="fmv-notice fmv-notice-muted">
                        <strong>FPGA Not Connected</strong>
                        <p style="margin:0.4rem 0 0;">${esc(data.reason || 'Start the Wukong bridge on the host machine and refresh this view.')}</p>
                    </div>
                </div>
            `;
        }

        host.innerHTML = headerHtml + inspectNoticeHtml + summaryHtml + bodyHtml + '</div>';
    }

    function delayMs(ms) {
        return new Promise(resolve => setTimeout(resolve, ms));
    }

    async function inspectLiveHeader(options) {
        if (_inspecting) return null;
        const opts = options || {};
        const maxAttempts = Number.isInteger(opts.maxAttempts) && opts.maxAttempts > 0 ? opts.maxAttempts : 30;
        const pollIntervalMs = Number.isInteger(opts.pollIntervalMs) && opts.pollIntervalMs >= 0 ? opts.pollIntervalMs : 500;

        if (!_lastData || !isGenesisConnected(_lastData)) {
            _inspectNotice = {
                level: 'error',
                text: 'Inspect Live Header is available only when a Genesis FPGA bridge is connected. No hardware command was sent.',
            };
            if (_lastData) renderBody(_lastData);
            return null;
        }
        const target = _lastData.physical_target || {};
        if (!target.device_uid || !target.session_id) {
            _inspectNotice = {
                level: 'error',
                text: 'No live identified board target is available. Refresh this view and retry; no hardware command was sent.',
            };
            renderBody(_lastData);
            return null;
        }

        _inspecting = true;
        _inspectNotice = {
            level: 'info',
            text: 'Read-only live RAM header inspection queued; waiting for board reply…',
        };
        renderBody(_lastData);

        try {
            const resp = await fetch(INSPECT_ENDPOINT, {
                method: 'POST',
                headers: inspectHeaders(),
                body: JSON.stringify({
                    target_device_uid: target.device_uid,
                    target_session_id: target.session_id,
                }),
            });
            let cmd = null;
            try { cmd = await resp.json(); } catch (_) {}
            if (!resp.ok || !cmd || cmd.ok === false) {
                if (resp.status === 401 || resp.status === 403) {
                    _inspectNotice = {
                        level: 'error',
                        text: 'Inspect Live Header denied (HTTP ' + resp.status + ') — supply the build/control token in this session and retry. No hardware command was sent.',
                    };
                } else {
                    const reason = (cmd && cmd.error) ? cmd.error : ('HTTP ' + resp.status);
                    _inspectNotice = {
                        level: 'error',
                        text: 'Inspect Live Header failed: ' + reason + ' — no board state was changed.',
                    };
                }
                return null;
            }

            const cmdId = cmd.id;
            let latest = null;
            for (let attempt = 0; attempt < maxAttempts; attempt++) {
                const condResp = await fetch(ENDPOINT, { cache: 'no-store' });
                if (condResp.ok) {
                    latest = await condResp.json();
                    _lastData = latest;
                    const lt = (latest && latest.physical_target) || {};
                    if (!latest.connected || lt.device_uid !== target.device_uid || lt.session_id !== target.session_id) {
                        _inspectNotice = {
                            level: 'error',
                            text: 'Board or bridge session changed while waiting for live header inspection.',
                        };
                        return latest;
                    }
                    const lastInspect = latest.hardware_controls && latest.hardware_controls.last_inspect;
                    const idMatched = cmdId != null && lastInspect && lastInspect.id === cmdId;
                    const headerPresentWithoutConflict =
                        latest.condition === 'live_header_only' &&
                        Boolean(latest.live_header) &&
                        !(lastInspect && lastInspect.id != null && cmdId != null && lastInspect.id !== cmdId);
                    if (cmdId == null || idMatched || headerPresentWithoutConflict) {
                        _inspectNotice = null;
                        return latest;
                    }
                }
                if (attempt + 1 < maxAttempts && pollIntervalMs > 0) {
                    await delayMs(pollIntervalMs);
                }
            }
            _inspectNotice = {
                level: 'info',
                text: 'Live header inspection was queued' + (cmdId != null ? ' (command #' + cmdId + ')' : '') + ', but no matching bridge reply arrived yet. Click Refresh or wait for auto-refresh.',
            };
            return latest;
        } catch (err) {
            _inspectNotice = {
                level: 'error',
                text: 'Inspect Live Header failed: ' + (err && err.message ? err.message : String(err)) + ' — no board state was changed.',
            };
            return null;
        } finally {
            _inspecting = false;
            if (_lastData) renderBody(_lastData);
        }
    }

    async function render(prefetched) {
        const host = document.getElementById('fpga-memory-body');
        if (!host) return null;
        if (!_inspecting) _inspectNotice = null;
        if (prefetched && typeof prefetched === 'object') {
            renderBody(prefetched);
            startPolling();
            return prefetched;
        }
        if (!_lastData) {
            host.innerHTML = '<div style="max-width:1160px;margin:0 auto;padding:1.25rem 1rem;color:#8b949e;">Checking live FPGA memory condition…</div>';
        }
        try {
            const resp = await fetch(ENDPOINT, { cache: 'no-store' });
            if (!resp.ok) throw new Error('HTTP ' + resp.status);
            const data = await resp.json();
            renderBody(data);
            startPolling();
            return data;
        } catch (err) {
            host.innerHTML = `<div style="max-width:1160px;margin:0 auto;padding:1.25rem 1rem;color:#f87171;">Could not read FPGA memory condition: ${esc(err.message)}</div>`;
            return null;
        }
    }

    function stopPolling() {
        if (_pollTimer) {
            clearInterval(_pollTimer);
            _pollTimer = null;
        }
    }

    function startPolling() {
        stopPolling();
        if (!_autoRefresh) return;
        _pollTimer = setInterval(function () {
            const el = document.getElementById(VIEW_ID);
            if (!el || !el.classList.contains('active')) {
                stopPolling();
                return;
            }
            fetch(ENDPOINT, { cache: 'no-store' })
                .then(r => r.ok ? r.json() : null)
                .then(data => { if (data) renderBody(data); })
                .catch(() => {});
        }, 4000);
    }

    function setAutoRefresh(enabled) {
        _autoRefresh = !!enabled;
        if (_autoRefresh) startPolling();
        else stopPolling();
    }

    async function probeDefaultView(options) {
        const opts = options || {};
        if (opts.hasExplicitHash) return false;
        try {
            const resp = await fetch(ENDPOINT, { cache: 'no-store' });
            if (!resp.ok) return false;
            const data = await resp.json();
            if (!data || data.connected !== true) return false;
            if (root._fpgaAutoDefaultCancelled) return false;
            root._startupLightningBoltLumpPending = false;
            root._startupDefaultView = VIEW_ID;
            if (typeof root.switchView === 'function') {
                root.switchView(VIEW_ID);
            }
            renderBody(data);
            startPolling();
            return true;
        } catch (_) {
            return false;
        }
    }

    root.FpgaMemoryView = {
        VIEW_ID: VIEW_ID,
        render: render,
        inspectLiveHeader: inspectLiveHeader,
        startPolling: startPolling,
        stopPolling: stopPolling,
        setAutoRefresh: setAutoRefresh,
        probeDefaultView: probeDefaultView,
        _renderBody: renderBody,
    };

    if (typeof module === 'object' && module.exports) {
        module.exports = root.FpgaMemoryView;
    }
})(typeof window === 'undefined' ? globalThis : window);
