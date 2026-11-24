/* Development Image as an IDE view. The read-only review and FPGA send
 * workflow stays in the same-origin content-only app; this shell owns the
 * header, navigation, hash route and the exact saved Namespace selection. */
(function(root) {
    'use strict';
    const VIEW = 'development-image';
    const APP = '/development-image/';
    let selection = '';
    // Read-only review selection; independent of NamespaceSelection.
    let review = '';
    const REVIEW_ID = /^([0-9a-f]{64}|latest)$/;
    let explicitSelection = false;
    let selectionEpoch = 0;
    let simulationMessage = 'Run or Step prepares the selected saved Namespace for private simulation. FPGA Load is a separate action.';
    function renderSimulation(message) {
        if (message) simulationMessage = message;
        const host = document.getElementById('developmentImageSimulationStatus');
        if (host) host.textContent = review
            ? 'Private build review is read-only. Close it before running or preparing a Namespace.'
            : simulationMessage;
    }
    function changedSelection(next) {
        if (selection !== next) {
            selectionEpoch++;
            root.DesignSimulation?.stop();
            root.DesignSimulation?.invalidate();
            simulationMessage = 'Selection changed. Run or Step will prepare this selected Namespace, not the previous image.';
        }
        selection = next;
        renderSimulation();
    }
    async function selectForSimulation() {
        if (review) throw Error('Private build review is read-only. Close it before running or preparing a Namespace. Nothing ran.');
        const ticket = selectionEpoch, exact = selection;
        if (!exact) throw Error('Select a saved Namespace in Development Image before running.');
        let key = exact;
        if (!/^namespace:/.test(key)) {
            const response = await fetch('/api/development-image/catalog', {cache:'no-store'});
            const result = await response.json();
            if (!response.ok) throw Error(result.error || 'Cannot read the saved Namespace catalog.');
            key = result.entries?.find(entry => entry.id === exact)?.selection_key;
        }
        if (!key || !/^namespace:(ascending|phase1|copy:[a-f0-9]{32})$/.test(key))
            throw Error('This selection is historical or uses the legacy image format. Select a saved Namespace supported by private simulation. No other image will run.');
        if (ticket !== selectionEpoch || !isActive()) throw Error('Development Image selection changed. Nothing ran.');
        if (!root.NamespaceDesignV1?.selectShared) throw Error('Namespace preparation is unavailable. Reload the IDE.');
        await root.NamespaceDesignV1.selectShared(key);
        if (ticket !== selectionEpoch || !isActive()) throw Error('Development Image selection changed during preparation. Nothing ran.');
        if (!root.NamespaceDesignV1.state.document) await root.NamespaceDesignV1.load();
        if (ticket !== selectionEpoch || !isActive()) throw Error('Development Image selection changed during loading. Nothing ran.');
        return true;
    }
    function stop() {
        selectionEpoch++;
        root.stopSim();
        renderSimulation('Simulation stopped. Pending selection or preparation cannot run.');
    }
    // One-shot, in-memory user request from Build Approval. Never derived from
    // the URL, so reloads and selections cannot start preparation.
    let pendingLoad = null;
    let loadCounter = 0;
    function deliverLoad() {
        const el = frame();
        if (review || !pendingLoad || !el || !el.contentWindow) return;
        el.contentWindow.postMessage({type: 'development-image:load',
            namespace: pendingLoad.namespace, requestId: pendingLoad.requestId,
            ...(pendingLoad.action ? {action:pendingLoad.action} : {})}, root.location.origin);
    }
    function requestLoad(namespace, action) {
        if (typeof namespace !== 'string' || !namespace || namespace.startsWith('bitstream:')) return false;
        loadCounter += 1;
        review = '';
        pendingLoad = {namespace, requestId: 'ba-' + Date.now().toString(36) + '-' + loadCounter, action};
        show(namespace);
        deliverLoad();
        return true;
    }

    function parseHash(hash) {
        const raw = String(hash || '').replace(/^#/, '');
        const at = raw.indexOf('?');
        const view = at < 0 ? raw : raw.slice(0, at);
        const params = new URLSearchParams(at < 0 ? '' : raw.slice(at + 1));
        const out = {view, namespace: params.get('namespace') || ''};
        const r = params.get('review');
        if (r && REVIEW_ID.test(r)) out.review = r;
        return out;
    }
    function routeFor(namespace, reviewId) {
        const q = [];
        if (namespace) q.push('namespace=' + encodeURIComponent(namespace));
        if (reviewId) q.push('review=' + encodeURIComponent(reviewId));
        return '#' + VIEW + (q.length ? '?' + q.join('&') : '');
    }
    function frameSrc(namespace, reviewId) {
        // Review frames load ONLY the review component (no namespace, no legacy views).
        if (reviewId) return APP + '?view=review&review=' + encodeURIComponent(reviewId);
        return APP + (namespace ? '?namespace=' + encodeURIComponent(namespace) : '');
    }
    function isActive() { return !!document.getElementById(VIEW)?.classList.contains('active'); }
    function frame() { return document.getElementById('developmentImageFrame'); }
    function syncHash() {
        if (parseHash(root.location.hash).view !== VIEW && !isActive()) return;
        const next = routeFor(selection, review);
        if (root.location.hash !== next)
            root.history.replaceState(null, '', root.location.pathname + root.location.search + next);
    }
    function load(force) {
        const el = frame();
        if (!el) return;
        const src = frameSrc(selection, review);
        if (force || el.getAttribute('src') !== src) el.setAttribute('src', src);
    }
    function show(namespace) {
        review = '';
        if (typeof namespace === 'string') {
            explicitSelection = true;
            changedSelection(namespace);
            root.NamespaceSelection?.remember(selection);
        } else if (!explicitSelection) changedSelection(root.NamespaceSelection?.current() ?? root.NamespaceSelection?.read() ?? selection);
        load(false);
        if (!isActive()) root.switchView(VIEW); else syncHash();
    }
    function openReview(id) {
        const next = typeof id === 'string' && REVIEW_ID.test(id) ? id : 'latest';
        selectionEpoch++; // Cancel pending Run/Step preparation, not the saved selection.
        review = next;
        pendingLoad = null;
        renderSimulation();
        load(false);
        if (!isActive()) root.switchView(VIEW); else syncHash();
        return true;
    }
    function closeReview() {
        if (!review) return;
        review = '';
        // Return to the prior Namespace frame; selection is unchanged and not re-persisted.
        renderSimulation();
        load(false);
        syncHash();
    }
    async function openDesigner(key) {
        if (typeof key !== 'string' || !/^namespace:(legacy|ascending|phase1|copy:[a-f0-9]{32})$/.test(key))
            throw Error('This is historical inspection. Select a saved Namespace to open its designer.');
        if (!root.NamespaceDesignV1?.selectShared)
            throw Error('The Namespace designer is not ready. Reload the IDE.');
        await root.NamespaceDesignV1.selectShared(key);
        root.switchView('namespace');
    }
    async function openFromNamespace(query, action) {
        try {
            const response = await fetch('/api/development-image/open?' + query, {cache: 'no-store'});
            if (!response.ok) {
                let message = 'Development Image could not open the saved Namespace.';
                try { message = (await response.json()).error || message; } catch (_) { /* keep default */ }
                throw Error(message);
            }
            const params = new URL(response.url, root.location.href).searchParams;
            const linked = params.get('selection') || params.get('namespace');
            if (!linked) throw Error('The saved Namespace identity was not returned. Nothing was changed or sent.');
            if (action === 'prepare' || action === 'load') requestLoad(linked, action);
            else show(linked);
        } catch (error) {
            root.alert(error.message + ' Nothing was changed or sent.');
        }
    }

    // Capture a linked selection before the shell rewrites the hash to the bare view id.
    const initial = parseHash(root.location.hash);
    if (initial.view === VIEW && initial.namespace) {
        explicitSelection = true;
        selection = initial.namespace;
        root.NamespaceSelection?.remember(selection);
    }
    if (initial.view === VIEW && initial.review) review = initial.review;

    const original = root.switchView;
    if (typeof original === 'function' && !original._developmentImage) {
        const wrapped = function(viewId) {
            const result = original.apply(this, arguments);
            if (viewId === VIEW && isActive()) {
                if (!explicitSelection) changedSelection(root.NamespaceSelection?.read() ?? selection);
                load(false); syncHash();
            }
            return result;
        };
        wrapped._developmentImage = true;
        root.switchView = wrapped;
    }

    // Back/forward and pasted links: follow the hash route and its selection.
    root.addEventListener('hashchange', () => {
        const route = parseHash(root.location.hash);
        if (route.view !== VIEW) {
            const views = Array.from(document.querySelectorAll('.view')).map(v => v.id);
            if (isActive() && views.includes(route.view)) root.switchView(route.view);
            return;
        }
        if (route.review) {
            if (route.namespace && route.namespace !== selection) { explicitSelection = true; changedSelection(route.namespace); }
            openReview(route.review);
            return;
        }
        review = '';
        show(route.namespace || undefined);
    });

    // The embedded app reports selection changes and its content height.
    root.addEventListener('message', event => {
        const el = frame();
        if (!el || event.origin !== root.location.origin || event.source !== el.contentWindow) return;
        const data = event.data || {};
        if (review) {
            // Review frames never receive load handoffs or change Namespace selection.
            if (data.type === 'development-image:height' && Number.isFinite(data.height))
                el.style.height = Math.max(480, Math.ceil(data.height)) + 'px';
            else if (data.type === 'development-image:review-close') closeReview();
            else if (data.type === 'development-image:review' && typeof data.review === 'string' && REVIEW_ID.test(data.review)) {
                review = data.review; syncHash();
            }
            return;
        }
        if (data.type === 'development-image:ready') {
            deliverLoad();
        } else if (data.type === 'development-image:load-accepted') {
            if (pendingLoad && data.requestId === pendingLoad.requestId) pendingLoad = null;
        } else if (data.type === 'development-image:selection' && typeof data.namespace === 'string') {
            explicitSelection = false;
            changedSelection(data.namespace);
            syncHash();
            deliverLoad();
        } else if (data.type === 'development-image:height' && Number.isFinite(data.height)) {
            el.style.height = Math.max(480, Math.ceil(data.height)) + 'px';
        } else if (data.type === 'development-image:navigate' && data.view === 'namespace') {
            root.switchView('namespace');
        }
    });

    root.DevelopmentImageView = {show, openDesigner, openFromNamespace, requestLoad,
        isActive, selectForSimulation, openReview, closeReview, review: () => review, renderSimulation, stop,
        pendingLoad: () => pendingLoad, parseHash, routeFor, frameSrc,
        selection: () => selection};
})(window);
