import { useEffect, useRef } from 'react';

/** One BackButton owner: dismiss the top sheet before navigating away. */
export function useTelegramLayout(canGoBack: boolean, goBack: () => void) {
  const current = useRef({ canGoBack, goBack });
  current.current = { canGoBack, goBack };
  useEffect(() => {
    let detach = () => {};
    const updateViewport = () => {
      const viewport = window.visualViewport;
      const height = Math.min(viewport?.height ?? innerHeight, window.Telegram?.WebApp?.viewportHeight || innerHeight);
      const style = document.documentElement.style;
      style.setProperty('--visible-height', `${height}px`);
      style.setProperty('--keyboard-bottom', `${Math.max(0, innerHeight - (viewport?.offsetTop ?? 0) - height)}px`);
      const input = document.activeElement;
      if (input instanceof HTMLInputElement && input.closest('.calculator-sheet')) input.scrollIntoView({ block: 'nearest' });
    };
    const connect = () => {
      detach();
      const app = window.Telegram?.WebApp;
      const button = app?.BackButton;
      const updateBack = () => {
        if (document.querySelector('dialog[open]') || current.current.canGoBack) button?.show();
        else button?.hide();
      };
      const back = () => {
        const dialogs = document.querySelectorAll<HTMLDialogElement>('dialog[open]');
        const top = dialogs[dialogs.length - 1];
        if (top) top.dispatchEvent(new Event('cancel', { cancelable: true }));
        else if (current.current.canGoBack) current.current.goBack();
      };
      const observer = new MutationObserver(updateBack);
      observer.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['open'] });
      button?.onClick(back);
      app?.onEvent?.('viewportChanged', updateViewport);
      updateBack(); updateViewport();
      detach = () => { observer.disconnect(); button?.offClick(back); app?.offEvent?.('viewportChanged', updateViewport); };
    };
    connect();
    window.addEventListener('kurs:telegram-ready', connect);
    window.addEventListener('resize', updateViewport);
    window.visualViewport?.addEventListener('resize', updateViewport);
    window.visualViewport?.addEventListener('scroll', updateViewport);
    return () => {
      detach(); window.removeEventListener('kurs:telegram-ready', connect);
      window.removeEventListener('resize', updateViewport);
      window.visualViewport?.removeEventListener('resize', updateViewport);
      window.visualViewport?.removeEventListener('scroll', updateViewport);
    };
  }, [canGoBack]);
}
