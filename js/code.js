// Style the toolbar after Prism creates it, including asynchronously loaded languages.
if (typeof Prism !== 'undefined') {
    Prism.hooks.add('complete', function (env) {
        const toolbar = env.element.closest('div.code-toolbar');
        const button = toolbar?.querySelector('.copy-to-clipboard-button');
        if (!button || button.querySelector('.code-copy__icon')) return;
        button.title = 'Copy code';
        const label = button.querySelector('span');
        label.classList.add('sr-only');
        label.setAttribute('aria-live', 'polite');
        label.setAttribute('aria-atomic', 'true');
        button.insertAdjacentHTML('beforeend', '<svg class="code-copy__icon" viewBox="0 0 24 24" aria-hidden="true"><use href="/assets/icons.svg#icon-copy"></use></svg><svg class="code-copy__check" viewBox="0 0 24 24" aria-hidden="true"><use href="/assets/icons.svg#icon-check"></use></svg>');
    });
}
