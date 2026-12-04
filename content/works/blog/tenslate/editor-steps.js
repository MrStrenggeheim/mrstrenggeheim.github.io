(() => {
  const figure = document.querySelector('.ts-board');
  if (!figure) return;
  const controls = figure.querySelector('.ts-controls');
  const image = figure.querySelector('img');
  const directory = new URL('.', image.src);
  const captions = {
    editor: 'Nine sites form a square lattice. Each site has a short diagonal leg of its own. Find A11 and A12 at the top left.',
    select: 'A11 and A12 are selected. Count the five legs that leave the pair. The horizontal bond between the two sites stays inside.',
    contract: 'One tensor replaces A11 and A12. Its five external legs survive, including both diagonal physical legs. Only the shared bond disappears.'
  };
  function render() {
    const step = controls.querySelector('[name="ts-step"]:checked').value;
    const theme = document.documentElement.dataset.theme === 'light' ? 'light' : 'dark';
    image.src = new URL(step + '-' + theme + '.webp', directory).href;
    image.alt = 'TenSlate in ' + theme + ' mode. ' + captions[step];
    image.setAttribute('aria-label', 'Preview image: ' + image.alt);
    figure.querySelector('figcaption').textContent = captions[step];
  }
  controls.addEventListener('change', render);
  new MutationObserver(render).observe(document.documentElement, {
    attributes: true, attributeFilter: ['data-theme']
  });
  render();
  controls.hidden = false;
})();
