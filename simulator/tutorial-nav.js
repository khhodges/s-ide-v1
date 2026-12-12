// Unified Self-Training Tutorial Navigation & IDE Linkage
// Enhances every Church Machine tutorial with:
//   - Clickable step pills & top/bottom Back/Next controls
//   - Ordered self-training curriculum (Previous Lesson / Next Lesson)
//   - Tailored "Practice in IDE" buttons that launch the live IDE and display
//     a floating "Back to Tutorial" return pill so learners never lose their place
//   - Keyboard Left/Right navigation and localStorage step persistence

(function (root) {
    'use strict';

    const STORAGE_KEY = 'church_tutorial_progress_v1';

    const CURRICULUM = [
        {
            id: 'fpgathreads',
            title: '3 Threads · FPGA & UIs',
            shortTitle: '3 Threads & FPGA',
            ideActions: [
                { label: 'HP-35 Calculator', fn: () => _openReplMode('hp35') },
                { label: 'Pure Math REPL', fn: () => _openReplMode('interactive') },
                { label: 'Dashboard', fn: () => _openView('dashboard') },
                { label: 'Builder → Testing', fn: () => _openBuilderTab('testing') }
            ]
        },
        {
            id: 'sliderule',
            title: 'Slide Rule & ISA Basics',
            shortTitle: 'Slide Rule',
            ideActions: [
                { label: 'Code Editor', fn: () => _openView('editor') },
                { label: 'ISA Reference', fn: () => _openView('reference') },
                { label: 'HP-35 Calculator', fn: () => _openReplMode('hp35') }
            ]
        },
        {
            id: 'cloomc',
            title: 'CLOOMC Language',
            shortTitle: 'CLOOMC Language',
            ideActions: [
                { label: 'Open Code Editor', fn: () => _openView('editor') },
                { label: 'Pure Math REPL', fn: () => _openReplMode('interactive') },
                { label: 'ISA Reference', fn: () => _openView('reference') }
            ]
        },
        {
            id: 'security',
            title: 'Capability Security',
            shortTitle: 'Security',
            ideActions: [
                { label: 'Dashboard (CRs)', fn: () => _openView('dashboard') },
                { label: 'Namespace Inspector', fn: () => _openView('namespace') },
                { label: 'Code Editor', fn: () => _openView('editor') }
            ]
        },
        {
            id: 'thread',
            title: 'Threads & CR5 Heaps',
            shortTitle: 'Threads',
            ideActions: [
                { label: 'Dashboard (Threads)', fn: () => _openView('dashboard') },
                { label: 'HP-35 (Thread 2)', fn: () => _openReplMode('hp35') },
                { label: 'Pure Math REPL (Thread 3)', fn: () => _openReplMode('interactive') }
            ]
        },
        {
            id: 'abstraction',
            title: 'Programmed Abstractions',
            shortTitle: 'Abstractions',
            ideActions: [
                { label: 'Abstractions View', fn: () => _openView('abstractions') },
                { label: 'LUMP Repository', fn: () => _openView('lumps') },
                { label: 'Code Editor', fn: () => _openView('editor') }
            ]
        },
        {
            id: 'namespace',
            title: 'Namespace Table & Slots',
            shortTitle: 'Namespace',
            ideActions: [
                { label: 'Namespace View', fn: () => _openView('namespace') },
                { label: 'Builder → Build DNA', fn: () => _openBuilderTab('build') },
                { label: 'Code Editor', fn: () => _openView('editor') }
            ]
        },
        {
            id: 'secureboot',
            title: 'Secure Boot & Genesis',
            shortTitle: 'Secure Boot',
            ideActions: [
                { label: 'Builder → Testing', fn: () => _openBuilderTab('testing') },
                { label: 'Dashboard', fn: () => _openView('dashboard') },
                { label: 'Namespace View', fn: () => _openView('namespace') }
            ]
        },
        {
            id: 'englishloops',
            title: 'English: Loops',
            shortTitle: 'Loops',
            ideActions: [
                { label: 'Try in Code Editor', fn: () => _openView('editor') },
                { label: 'Dashboard', fn: () => _openView('dashboard') }
            ]
        },
        {
            id: 'englishstring',
            title: 'English: Strings',
            shortTitle: 'Strings',
            ideActions: [
                { label: 'Try in Code Editor', fn: () => _openView('editor') },
                { label: 'Dashboard', fn: () => _openView('dashboard') }
            ]
        },
        {
            id: 'englishcontact',
            title: 'English: Contacts',
            shortTitle: 'Contacts',
            ideActions: [
                { label: 'Try in Code Editor', fn: () => _openView('editor') },
                { label: 'Abstractions View', fn: () => _openView('abstractions') }
            ]
        }
    ];

    const _instances = {};
    let _activeReturnState = null;

    function _openView(viewId) {
        if (typeof root.switchView === 'function') root.switchView(viewId);
    }

    function _openReplMode(mode) {
        if (typeof root.switchView === 'function') root.switchView('repl');
        if (typeof root.switchMathMode === 'function') root.switchMathMode(mode);
    }

    function _openBuilderTab(tab) {
        if (typeof root.switchView === 'function') root.switchView('builder');
        if (typeof root.switchBuilderViewTab === 'function') root.switchBuilderViewTab(tab);
    }

    function _loadProgress() {
        try {
            const raw = root.localStorage && root.localStorage.getItem(STORAGE_KEY);
            return raw ? JSON.parse(raw) : {};
        } catch (_) {
            return {};
        }
    }

    function _saveProgress(tutorialId, stepIdx, totalSteps) {
        try {
            if (!root.localStorage) return;
            const data = _loadProgress();
            const prev = data[tutorialId] || {};
            data[tutorialId] = {
                step: stepIdx,
                completed: Boolean(prev.completed || (totalSteps > 0 && stepIdx >= totalSteps - 1))
            };
            root.localStorage.setItem(STORAGE_KEY, JSON.stringify(data));
        } catch (_) {}
    }

    function _metaOf(tutorialId) {
        const idx = CURRICULUM.findIndex((c) => c.id === tutorialId);
        if (idx < 0) return { idx: -1, meta: null, prev: null, next: null };
        return {
            idx,
            meta: CURRICULUM[idx],
            prev: idx > 0 ? CURRICULUM[idx - 1] : null,
            next: idx < CURRICULUM.length - 1 ? CURRICULUM[idx + 1] : null
        };
    }

    function _shortStepLabel(step, index) {
        const raw = (step && step.title ? String(step.title) : `Step ${index + 1}`)
            .replace(/^[\u2460-\u2473\u2776-\u277F\s]+/, '')
            .split(/\s[\u2014\u2013—–:]\s/)[0]
            .trim();
        return raw.length > 28 ? raw.slice(0, 27) + '\u2026' : raw;
    }

    function _escapeHtml(s) {
        return String(s || '')
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;');
    }

    function _showReturnPill(tutorialId, stepIdx, totalSteps) {
        if (typeof document === 'undefined' || !document.body) return;
        const { meta } = _metaOf(tutorialId);
        const label = meta ? meta.shortTitle : tutorialId;
        _activeReturnState = { tutorialId, stepIdx, totalSteps };

        let pill = document.getElementById('tutorialReturnPill');
        if (!pill) {
            pill = document.createElement('div');
            pill.id = 'tutorialReturnPill';
            pill.style.cssText = 'position:fixed;bottom:18px;right:18px;z-index:9500;display:flex;align-items:center;gap:0.45rem;background:rgba(15,20,34,0.96);border:1px solid #daa520;border-radius:999px;padding:0.42rem 0.85rem;box-shadow:0 8px 24px rgba(0,0,0,0.45);font-size:0.82rem;color:#f8e3a3;';
            document.body.appendChild(pill);
        }
        pill.style.display = 'flex';
        pill.innerHTML =
            `<button type="button" onclick="TutorialNav.returnToTutorial()" style="background:none;border:none;color:#f8e3a3;font-weight:600;cursor:pointer;padding:0;font-size:0.82rem;">&larr; Return to Tutorial: ${_escapeHtml(label)} (${stepIdx + 1}/${totalSteps})</button>` +
            `<button type="button" onclick="TutorialNav.dismissReturnPill()" aria-label="Dismiss" style="background:none;border:none;color:#94a3b8;cursor:pointer;padding:0 0.15rem;font-size:0.9rem;line-height:1;">&times;</button>`;
    }

    function dismissReturnPill() {
        _activeReturnState = null;
        if (typeof document === 'undefined') return;
        const pill = document.getElementById('tutorialReturnPill');
        if (pill) pill.style.display = 'none';
    }

    function returnToTutorial() {
        const st = _activeReturnState;
        dismissReturnPill();
        if (typeof root.switchView === 'function') root.switchView('tutorial');
        if (st && typeof root.selectTutorial === 'function') {
            root.selectTutorial(st.tutorialId);
            const inst = _instances[st.tutorialId];
            if (inst && typeof inst.goToStep === 'function') {
                inst.goToStep(st.stepIdx);
            }
        }
    }

    function launchIdeAction(tutorialId, actionIdx) {
        const { meta } = _metaOf(tutorialId);
        if (!meta || !meta.ideActions || !meta.ideActions[actionIdx]) return;
        const inst = _instances[tutorialId];
        const stepIdx = inst ? Math.max(0, inst.currentStep || 0) : 0;
        const totalSteps = inst && Array.isArray(inst.steps) ? inst.steps.length : 1;
        _showReturnPill(tutorialId, stepIdx, totalSteps);
        try {
            meta.ideActions[actionIdx].fn();
        } catch (_) {}
    }

    function goToStep(tutorialId, idx) {
        const inst = _instances[tutorialId];
        if (!inst || !Array.isArray(inst.steps)) return;
        const clamped = Math.max(0, Math.min(idx, inst.steps.length - 1));
        inst.currentStep = clamped;
        inst.render('tutorialView');
        _scrollTutorialTop();
    }

    function stepForward(tutorialId) {
        const inst = _instances[tutorialId];
        if (!inst || !Array.isArray(inst.steps)) return;
        if (inst.currentStep < inst.steps.length - 1) {
            inst.currentStep++;
            inst.render('tutorialView');
            _scrollTutorialTop();
        } else {
            const { next } = _metaOf(tutorialId);
            if (next && typeof root.selectTutorial === 'function') {
                root.selectTutorial(next.id);
                _scrollTutorialTop();
            } else {
                inst.currentStep = 0;
                inst.render('tutorialView');
                _scrollTutorialTop();
            }
        }
    }

    function stepBack(tutorialId) {
        const inst = _instances[tutorialId];
        if (!inst || !Array.isArray(inst.steps)) return;
        if (inst.currentStep > 0) {
            inst.currentStep--;
            inst.render('tutorialView');
            _scrollTutorialTop();
        } else {
            const { prev } = _metaOf(tutorialId);
            if (prev && typeof root.selectTutorial === 'function') {
                root.selectTutorial(prev.id);
                _scrollTutorialTop();
            }
        }
    }

    function _scrollTutorialTop() {
        if (typeof document === 'undefined') return;
        const view = document.getElementById('tutorial');
        if (view && typeof view.scrollTo === 'function') view.scrollTo({ top: 0, behavior: 'smooth' });
        if (typeof root.scrollTo === 'function') root.scrollTo({ top: 0, behavior: 'smooth' });
    }

    function _syncSelectorBadges() {
        if (typeof document === 'undefined') return;
        const prog = _loadProgress();
        CURRICULUM.forEach((c) => {
            const btn = document.getElementById('tutSelect-' + c.id);
            if (!btn) return;
            const done = Boolean(prog[c.id] && prog[c.id].completed);
            btn.dataset.completed = done ? '1' : '0';
        });
    }

    function enhance(containerId, tutorialId, instance) {
        if (typeof document === 'undefined') return;
        const container = document.getElementById(containerId);
        if (!container || !instance || !Array.isArray(instance.steps) || !instance.steps.length) return;

        // Hide the return pill whenever the user is back inside the tutorial
        dismissReturnPill();

        const stepIdx = Math.max(0, Math.min(instance.currentStep || 0, instance.steps.length - 1));
        const total = instance.steps.length;
        _saveProgress(tutorialId, stepIdx, total);
        _syncSelectorBadges();

        const { meta, prev, next } = _metaOf(tutorialId);
        const wrapper = container.querySelector('.sr-wrapper') || container;
        const header = wrapper.querySelector('.sr-header');
        const body = wrapper.querySelector('.sr-body') || wrapper;

        // 1. Add clickable step pills under the header controls (avoid duplicating if tutorial rendered its own)
        if (header && !header.querySelector('.tut-step-pills') && !header.querySelector('[data-tut-own-pills="1"]')) {
            const pills = document.createElement('div');
            pills.className = 'tut-step-pills';
            pills.style.cssText = 'display:flex;flex-wrap:wrap;gap:0.3rem;margin-top:0.65rem;justify-content:center;';
            pills.innerHTML = instance.steps.map((s, i) => {
                const active = i === stepIdx;
                return `<button type="button" onclick="TutorialNav.goToStep('${tutorialId}', ${i})" style="padding:0.2rem 0.55rem;font-size:0.74rem;border-radius:4px;cursor:pointer;border:1px solid ${active ? '#daa520' : 'rgba(218,165,32,0.28)'};background:${active ? 'rgba(218,165,32,0.24)' : 'rgba(0,0,0,0.22)'};color:${active ? '#f8e3a3' : '#9ca3af'};">${i + 1}. ${_escapeHtml(_shortStepLabel(s, i))}</button>`;
            }).join('');
            header.appendChild(pills);
        }

        // 2. Add unified bottom self-training footer: Practice in IDE + Back/Next + Prev/Next Lesson
        const existingFooter = wrapper.querySelector('.tut-selftrain-footer');
        if (existingFooter) existingFooter.remove();

        const footer = document.createElement('div');
        footer.className = 'tut-selftrain-footer';
        footer.style.cssText = 'margin-top:1.1rem;padding:0.9rem 1rem;background:rgba(12,16,28,0.72);border:1px solid rgba(218,165,32,0.26);border-radius:8px;display:flex;flex-direction:column;gap:0.75rem;';

        // Practice in IDE strip
        if (meta && meta.ideActions && meta.ideActions.length) {
            const ideRow = document.createElement('div');
            ideRow.style.cssText = 'display:flex;flex-wrap:wrap;align-items:center;gap:0.45rem;';
            ideRow.innerHTML =
                `<span style="font-size:0.78rem;color:#daa520;font-weight:700;text-transform:uppercase;letter-spacing:0.04em;margin-right:0.25rem;">Practice in IDE:</span>` +
                meta.ideActions.map((act, i) =>
                    `<button type="button" class="btn btn-tutorial" onclick="TutorialNav.launchIdeAction('${tutorialId}', ${i})" style="font-size:0.8rem;padding:0.28rem 0.65rem;">${_escapeHtml(act.label)} &rarr;</button>`
                ).join('');
            footer.appendChild(ideRow);
        }

        // Bottom step forward/back + curriculum linkage row
        const navRow = document.createElement('div');
        navRow.style.cssText = 'display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:0.5rem;border-top:1px solid rgba(218,165,32,0.16);padding-top:0.65rem;';

        const isFirst = stepIdx <= 0;
        const isLast = stepIdx >= total - 1;
        const backLabel = isFirst && prev ? `&laquo; Prev Lesson: ${_escapeHtml(prev.shortTitle)}` : '&laquo; Back';
        const backDisabled = isFirst && !prev ? 'disabled' : '';
        const nextLabel = isLast && next
            ? `Next Lesson: ${_escapeHtml(next.shortTitle)} &raquo;`
            : (isLast ? 'Restart Lesson' : 'Next Step &raquo;');

        navRow.innerHTML =
            `<button type="button" class="btn btn-tutorial" onclick="TutorialNav.stepBack('${tutorialId}')" ${backDisabled}>${backLabel}</button>` +
            `<span class="tutorial-progress" style="font-size:0.82rem;color:#94a3b8;">Step ${stepIdx + 1} of ${total}${meta ? ` &middot; ${_escapeHtml(meta.shortTitle)}` : ''}</span>` +
            `<button type="button" class="btn btn-tutorial" onclick="TutorialNav.stepForward('${tutorialId}')">${nextLabel}</button>`;
        footer.appendChild(navRow);

        body.appendChild(footer);
    }

    function attach(instance, tutorialId) {
        if (!instance || !tutorialId) return instance;
        _instances[tutorialId] = instance;
        if (instance._tutNavAttached) return instance;
        instance._tutNavAttached = true;

        // Start on Step 0 (not blank -1) unless already positioned
        if (typeof instance.currentStep !== 'number' || instance.currentStep < 0) {
            const saved = _loadProgress()[tutorialId];
            if (saved && typeof saved.step === 'number' && Array.isArray(instance.steps) && saved.step >= 0 && saved.step < instance.steps.length) {
                instance.currentStep = saved.step;
            } else {
                instance.currentStep = 0;
            }
        }

        if (typeof instance.goToStep !== 'function') {
            instance.goToStep = function (idx) {
                if (!Array.isArray(this.steps)) return;
                this.currentStep = Math.max(0, Math.min(idx, this.steps.length - 1));
                this.render('tutorialView');
            };
        }

        const origRender = instance.render.bind(instance);
        instance.render = function (containerId) {
            if (typeof this.currentStep !== 'number' || this.currentStep < 0) {
                this.currentStep = 0;
            }
            origRender(containerId);
            enhance(containerId, tutorialId, this);
        };

        return instance;
    }

    // Keyboard Left/Right arrows while viewing Tutorial
    if (typeof document !== 'undefined') {
        document.addEventListener('keydown', function (e) {
            if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
            if (e.altKey || e.ctrlKey || e.metaKey) return;
            const tag = (e.target && e.target.tagName || '').toLowerCase();
            if (tag === 'input' || tag === 'textarea' || tag === 'select' || (e.target && e.target.isContentEditable)) return;
            const tutView = document.getElementById('tutorial');
            if (!tutView || !tutView.classList.contains('active')) return;
            const activeId = typeof root.activeTutorial === 'string' ? root.activeTutorial : null;
            if (!activeId || !_instances[activeId]) return;
            e.preventDefault();
            if (e.key === 'ArrowRight') stepForward(activeId);
            else stepBack(activeId);
        });
    }

    const api = {
        CURRICULUM,
        attach,
        enhance,
        goToStep,
        stepForward,
        stepBack,
        launchIdeAction,
        returnToTutorial,
        dismissReturnPill
    };

    if (typeof root !== 'undefined') root.TutorialNav = api;
    if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
