
// Injected only on the owner's page with this session's separate permission.
if (!WATCH && window.spliceControl) {
  const button = document.createElement('button');
  button.className = 'tool';
  button.id = 'pcType';
  button.textContent = 'Type';
  button.setAttribute('aria-label', 'Type on PC');
  $('clipb').after(button);
  const dialog = document.createElement('dialog');
  dialog.setAttribute('aria-label', 'Type on PC');
  dialog.style.cssText = 'border:0;border-radius:20px;background:#122336ee;color:white;width:min(92vw,32rem);padding:10px';
  document.body.append(dialog);
  let panel, poll, owner, chosen;
  function giveUp() { // the PC forgets the window at once. If this gets lost, it forgets it by itself after 10 seconds
    if (!chosen) return;
    const target = chosen;
    chosen = null;
    fetch('/typing-target', {method:'POST', redirect:'error', cache:'no-store', keepalive:true,
      headers:{'Content-Type':'application/json', 'X-Splice-Control':window.spliceControl},
      body:JSON.stringify({target, close:true})}).catch(() => {});
  }
  function closeTyping() {
    clearTimeout(poll);
    owner = null;
    giveUp();
    panel?.destroy();
    panel = null;
    dialog.close();
    dialog.replaceChildren();
    window.pcTyping = false;
  }
  function disconnected() {
    if (!panel?.preserveDraft()) return closeTyping();
    clearTimeout(poll);
    giveUp();
    owner = null; // Reject late replies. Keep the local draft until explicit dismissal.
  }
  window.closeTyping = closeTyping;
  dialog.oncancel = closeTyping;
  document.addEventListener('visibilitychange', () => { if (document.hidden) closeTyping(); });
  window.addEventListener('pagehide', closeTyping);

  button.onclick = async () => {
    if (shade || locked || window.pcTyping) return hint('Unlock the view first.');
    dismissApps();
    letGo(true);
    window.hideWrist?.();
    window.pcTyping = true;
    const sessionId = owner = {};
    const current = () => owner === sessionId;
    async function post(path, body, signal = AbortSignal.timeout(5000)) {
      const response = await fetch(path, {method:'POST', redirect:'error', cache:'no-store', signal,
        headers:{'Content-Type':'application/json', 'X-Splice-Control':window.spliceControl},
        body:JSON.stringify(body)});
      if (!current()) throw Error();
      if (response.status === 403 || response.status === 409) {
        if (response.status === 403) button.remove();
        disconnected();
        hint('Permission or window changed. Check the PC before retrying.');
      }
      if (!response.ok) throw Error();
      return response.json();
    }
    try {
      const {target, title} = await post('/typing-target', {});
      if (!current()) return;
      chosen = target;
      let number = 0;
      const name = document.createElement('div');
      name.textContent = 'Window · ' + title;
      name.style.cssText = 'overflow-wrap:anywhere;max-height:12vh;overflow:auto';
      const choose = document.createElement('button'), cancel = document.createElement('button');
      choose.textContent = 'Type here';
      cancel.textContent = 'Cancel';
      choose.onclick = () => {
        choose.remove();
        cancel.remove();
        panel = window.spliceTyping(dialog, async (action, signal) =>
          (await post('/type', {target, n: ++number, ...action}, signal)).ok === true, closeTyping);
      };
      cancel.onclick = closeTyping;
      dialog.append(name, choose, cancel);
      dialog.showModal();
      async function verify() {
        try {
          await post('/typing-target', {target});
          if (current()) poll = setTimeout(verify, 1500);
        } catch {
          if (current()) disconnected();
        }
      }
      poll = setTimeout(verify, 1500);
    } catch {
      if (current()) {
        closeTyping();
        hint('Bring a shared window to the front first.');
      }
    }
  };
}
