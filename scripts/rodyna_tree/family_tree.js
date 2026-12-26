/*
 * Rodyna – інтерактивність полотна родового дерева.
 * Масштабування, панорамування, початковий показ головної особи.
 */
const FT_GRAPH_MIN_SCALE = 0.35;
const FT_GRAPH_MAX_SCALE = 1.5;
function ftGraphBaseSize(graph) {
  const width = Number(graph.dataset.width || graph.offsetWidth || 0);
  const height = Number(graph.dataset.height || graph.offsetHeight || 0);
  return { width, height };
}

function ftSetGraphScale(wrap, scale, mode) {
  const graph = wrap.querySelector('[data-ft-graph]');
  const stage = wrap.querySelector('[data-ft-graph-stage]');
  if (!graph || !stage) return;

  const size = ftGraphBaseSize(graph);
  if (!size.width || !size.height) return;

  const nextScale = Math.max(FT_GRAPH_MIN_SCALE, Math.min(FT_GRAPH_MAX_SCALE, scale));
  graph.dataset.scale = String(nextScale);
  graph.style.transform = 'scale(' + nextScale + ')';
  stage.style.width = Math.ceil(size.width * nextScale) + 'px';
  stage.style.height = Math.ceil(size.height * nextScale) + 'px';

  if (mode) wrap.dataset.ftScaleMode = mode;
  const resetButton = wrap.querySelector('[data-ft-zoom-reset]');
  if (resetButton) resetButton.textContent = Math.round(nextScale * 100) + '%';
}

function ftFitGraphToWidth(wrap) {
  const graph = wrap.querySelector('[data-ft-graph]');
  if (!graph) return;
  const size = ftGraphBaseSize(graph);
  if (!size.width) return;

  const available = Math.max(320, wrap.clientWidth - 48);
  const fitScale = Math.min(1, available / size.width);
  ftSetGraphScale(wrap, fitScale, 'fit');
}

// Мале дерево показуємо цілком, велике – читабельно, з головною особою посередині.
function ftShowFocus(wrap) {
  ftFitGraphToWidth(wrap);
  const graph = wrap.querySelector('[data-ft-graph]');
  const focus = wrap.querySelector('.ft-card.self');
  if (!graph || !focus || Number(graph.dataset.scale) >= 0.7) return;
  ftSetGraphScale(wrap, 0.7, 'manual');
  const node = focus.closest('.ft-graph-node');
  const stage = wrap.querySelector('[data-ft-graph-stage]');
  const k = 0.7;
  wrap.scrollLeft = stage.offsetLeft - wrap.offsetLeft + (node.offsetLeft + node.offsetWidth / 2) * k - wrap.clientWidth / 2;
  wrap.scrollTop = stage.offsetTop - wrap.offsetTop + (node.offsetTop + node.offsetHeight / 2) * k - wrap.clientHeight / 2;
}

function ftEnableGraphViewportControls(root) {
  (root || document).querySelectorAll('.ft-wrap').forEach((wrap) => {
    const graph = wrap.querySelector('[data-ft-graph]');
    if (!graph || wrap.dataset.ftViewportReady === '1') return;
    wrap.dataset.ftViewportReady = '1';

    requestAnimationFrame(() => ftShowFocus(wrap));

    const fitButton = wrap.querySelector('[data-ft-fit]');
    const zoomOutButton = wrap.querySelector('[data-ft-zoom-out]');
    const resetButton = wrap.querySelector('[data-ft-zoom-reset]');
    const zoomInButton = wrap.querySelector('[data-ft-zoom-in]');

    if (fitButton) {
      fitButton.addEventListener('click', () => ftFitGraphToWidth(wrap));
    }
    if (zoomOutButton) {
      zoomOutButton.addEventListener('click', () => {
        const current = Number((wrap.querySelector('[data-ft-graph]') || graph).dataset.scale || 1);
        ftSetGraphScale(wrap, current - 0.1, 'manual');
      });
    }
    if (resetButton) {
      resetButton.addEventListener('click', () => ftSetGraphScale(wrap, 1, 'manual'));
    }
    if (zoomInButton) {
      zoomInButton.addEventListener('click', () => {
        const current = Number((wrap.querySelector('[data-ft-graph]') || graph).dataset.scale || 1);
        ftSetGraphScale(wrap, current + 0.1, 'manual');
      });
    }
  });
}

function ftEnableTreePanning(root) {
  (root || document).querySelectorAll('.ft-wrap').forEach((wrap) => {
    if (!wrap.querySelector('.ft-graph')) return;
    if (wrap.dataset.panReady === '1') return;
    wrap.dataset.panReady = '1';
    wrap.classList.add('ft-pan-enabled');

    let activePointerId = null;
    let startX = 0;
    let startY = 0;
    let startScrollLeft = 0;
    let startScrollTop = 0;
    let moved = false;

    wrap.addEventListener('pointerdown', (event) => {
      if (event.button !== undefined && event.button !== 0) return;
      if (event.target.closest('a, button, input, select, textarea, summary')) return;

      activePointerId = event.pointerId;
      startX = event.clientX;
      startY = event.clientY;
      startScrollLeft = wrap.scrollLeft;
      startScrollTop = wrap.scrollTop;
      moved = false;
      wrap.classList.add('is-panning');
      wrap.setPointerCapture(activePointerId);
    });

    wrap.addEventListener('pointermove', (event) => {
      if (activePointerId !== event.pointerId) return;
      const dx = event.clientX - startX;
      const dy = event.clientY - startY;
      if (Math.abs(dx) > 3 || Math.abs(dy) > 3) moved = true;
      wrap.scrollLeft = startScrollLeft - dx;
      wrap.scrollTop = startScrollTop - dy;
      if (moved) event.preventDefault();
    });

    function stopPan(event) {
      if (activePointerId !== event.pointerId) return;
      if (wrap.hasPointerCapture(activePointerId)) {
        wrap.releasePointerCapture(activePointerId);
      }
      activePointerId = null;
      wrap.classList.remove('is-panning');
    }

    wrap.addEventListener('pointerup', stopPan);
    wrap.addEventListener('pointercancel', stopPan);
    wrap.addEventListener('lostpointercapture', () => {
      activePointerId = null;
      wrap.classList.remove('is-panning');
    });

    wrap.addEventListener('click', (event) => {
      if (!moved) return;
      event.preventDefault();
      event.stopPropagation();
      moved = false;
    }, true);
  });
}

document.addEventListener('DOMContentLoaded', () => {
  ftEnableGraphViewportControls();
  ftEnableTreePanning();
});

window.addEventListener('resize', () => {
  document.querySelectorAll('.ft-wrap[data-ft-scale-mode="fit"]').forEach((wrap) => {
    ftFitGraphToWidth(wrap);
  });
});
