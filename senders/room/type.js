// Standalone. The caller owns authorization, target selection and delivery.
window.spliceTyping = function (parent, send, onClose) {
  const panel = document.createElement('div');
  const root = panel.attachShadow({mode: 'open'});
  root.innerHTML = `
    <style>
      :host {display:block;max-width:32rem;color:white;font:16px system-ui}
      :host([hidden]) {display:none}
      section {padding:14px;border:1px solid #ffffff3d;border-radius:22px;background:#16263be0;
        box-shadow:0 10px 36px #0004;max-height:76dvh;overflow:auto;overscroll-behavior:contain}
      @supports ((backdrop-filter:blur(1px)) or (-webkit-backdrop-filter:blur(1px))) {
        section {background:linear-gradient(155deg,#ffffff2e,#ffffff0d 38%,#ffffff1f);
          -webkit-backdrop-filter:blur(14px) saturate(1.8) brightness(.36);
          backdrop-filter:blur(14px) saturate(1.8) brightness(.36)}
      }
      header,div {display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:8px}
      strong {flex:1}
      button,textarea {font:inherit;color:inherit;background:#ffffff19;border:1px solid #ffffff42;
        border-radius:13px;padding:8px;box-sizing:border-box}
      button {min-width:44px;min-height:44px;flex:1;touch-action:manipulation}
      header button {flex:none}
      button:active {background:#ffffff55}
      button:disabled {opacity:.55}
      #send {background:#97ffdb;color:#092434;font-weight:650}
      #mic[aria-pressed=true] {background:#913645}
      textarea {display:block;width:100%;background:#0005;margin-bottom:10px;user-select:text;
        -webkit-user-select:text;touch-action:auto}
      p {font-size:14px;line-height:1.4;margin:6px 0}
      #status {min-height:1.4em;color:#bcffe7}
    </style>
    <section aria-label="Type on PC">
      <header><strong>Type on PC</strong><button type="button" aria-label="Close typing">✕</button></header>
      <textarea rows="3" aria-label="Text for PC" autocomplete="off" placeholder="Type or dictate here"></textarea>
      <p id="privacy">Speech may be processed by your browser’s maker, such as Apple.</p>
      <div>
        <button type="button" id="mic" aria-label="Microphone" aria-pressed="false" aria-describedby="privacy">Mic</button>
        <button type="button" id="clear">Clear</button>
        <button type="button" id="send">Send</button>
      </div>
      <p role="status" id="status"></p>
      <div id="keys"></div>
    </section>`;
  const find = selector => root.querySelector(selector);
  const box = find('textarea'), mic = find('#mic'), status = find('#status');
  // Preserve browser defaults (including paste and selection) inside the panel.
  for (const type of ('keydown keypress keyup beforeinput input paste compositionstart compositionupdate ' +
      'compositionend pointerdown pointermove pointerup pointercancel touchstart touchmove touchend ' +
      'touchcancel click dblclick mousedown mousemove mouseup wheel contextmenu').split(' ')) {
    panel.addEventListener(type, event => event.stopPropagation());
  }
  let listening = null, busy = false, pending = null;
  const fallback = 'You can type or use keyboard dictation.';

  function stop(message = '') {
    const speech = listening;
    listening = null;
    mic.textContent = 'Mic';
    mic.setAttribute('aria-pressed', 'false');
    status.textContent = message;
    if (speech) {
      try { speech.abort(); } catch {} // Ignore callbacks from a finished session.
    }
  }

  mic.onclick = () => {
    if (listening) return stop('Stopped. Review your text.');
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Recognition) return stop('Speech recognition unavailable. ' + fallback);
    const draft = box.value;
    try {
      const speech = listening = new Recognition();
      speech.interimResults = true;
      speech.onresult = event => {
        if (speech !== listening) return;
        const words = Array.from(event.results, result => result[0].transcript).join(' ').trim();
        box.value = draft + (words && draft && !/\s$/.test(draft) ? ' ' : '') + words;
        box.scrollTop = box.scrollHeight;
      };
      speech.onerror = event => {
        if (speech !== listening) return;
        const reason = event.error === 'no-speech' ? 'No speech heard.' :
          ['not-allowed', 'service-not-allowed'].includes(event.error) ?
            'Microphone access denied.' : 'Speech recognition stopped.';
        stop(reason + ' ' + fallback);
      };
      speech.onend = () => {
        if (speech === listening) stop(box.value === draft ? 'No speech heard. ' + fallback : 'Review before sending.');
      };
      mic.textContent = 'Stop';
      mic.setAttribute('aria-pressed', 'true');
      status.textContent = 'Listening…';
      speech.start();
    } catch {
      stop('Could not start the microphone. ' + fallback);
    }
  };
  box.oninput = () => stop();
  find('#clear').onclick = () => {
    stop();
    box.value = '';
    box.focus();
  };

  let expired = false;
  async function deliver(action) {
    if (expired || busy) return;
    stop();
    if ('text' in action) {
      if (!action.text) return stop('Type something first.');
      if (Array.from(action.text).length > 2000) return stop('Use at most 2,000 characters.');
    }
    busy = true;
    const buttons = root.querySelectorAll('div button');
    buttons.forEach(button => button.disabled = true);
    status.textContent = 'Sending…';
    const controller = pending = new AbortController();
    const cancelled = new Promise(resolve => {
      controller.signal.addEventListener('abort', () => resolve(false), {once:true});
    });
    const timer = setTimeout(() => controller.abort(), 5000);
    try {
      const ok = await Promise.race([send(action, controller.signal), cancelled]);
      if (ok !== true || controller.signal.aborted) throw new Error();
      if ('text' in action && box.value === action.text) box.value = '';
      status.textContent = 'Sent.';
    } catch {
      if (expired) return;
      status.textContent = 'text' in action ?
        'Send failed. Some text may already have been typed. Check the PC before retrying.' :
        'Send failed. Check the PC before retrying.';
    } finally {
      clearTimeout(timer);
      pending = null;
      busy = false;
      if (!expired) buttons.forEach(button => button.disabled = false);
    }
  }
  find('#send').onclick = () => deliver({text: box.value});
  const keys = {Enter:'Enter', Backspace:'Backspace', Tab:'Tab', Escape:'Escape',
    ArrowLeft:'←', ArrowUp:'↑', ArrowDown:'↓', ArrowRight:'→'};
  for (const [key, label] of Object.entries(keys)) {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = label;
    button.setAttribute('aria-label', key.replace('Arrow', 'Arrow '));
    button.onclick = () => deliver({key});
    find('#keys').append(button);
  }

  function pause() {
    if (listening) stop('Listening stopped.');
  }
  function visibility() {
    if (document.hidden) pause();
  }
  function close() {
    pause();
    box.blur();
    panel.hidden = true;
  }
  find('header button').onclick = onClose || close;
  document.addEventListener('visibilitychange', visibility);
  window.addEventListener('pagehide', pause);
  parent.append(panel);
  return {
    close,
    open() { panel.hidden = false; },
    preserveDraft() {
      if (!box.value) return false;
      expired = true;
      pending?.abort();
      pause();
      box.readOnly = true;
      root.querySelectorAll('div button').forEach(button => button.disabled = true);
      status.textContent = 'Connection changed. Check the PC and copy your draft before closing.';
      return true;
    },
    destroy() {
      pending?.abort();
      close();
      document.removeEventListener('visibilitychange', visibility);
      window.removeEventListener('pagehide', pause);
      box.value = '';
      panel.remove();
    }
  };
};
