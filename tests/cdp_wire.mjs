// UX-2010: the CDP reply path and the settle loop, apart from the socket so a fake target can drive them.

// A CDP reply that carries `error`, named by the method that asked.
export class CdpError extends Error {
  constructor(method, error) {
    super(`CDP ${method}: ${error?.message ?? JSON.stringify(error)}`);
    this.cdp = error;
  }
}

// What an evaluate gets while a navigation swaps the document: not settled yet, never a failure.
export const LOST_CONTEXT = /Cannot find context with specified id|Execution context was destroyed|Inspected target navigated or closed/;

// `send(method, params)` over `ws`; `reply(message)` settles its call and says whether it was one.
export function wire(ws) {
  let id = 0;
  const pending = new Map();
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const n = ++id;
    pending.set(n, { method, resolve, reject });
    ws.send(JSON.stringify({ id: n, method, params }));
  });
  const reply = (message) => {
    const call = message.id && pending.get(message.id);
    if (!call) return false;
    pending.delete(message.id);
    if (message.error) call.reject(new CdpError(call.method, message.error));
    else call.resolve(message.result);
    return true;
  };
  return { send, reply };
}

// One settle read: the page's value, or `fallback` while the context is being replaced.
export async function settleRead(send, params, fallback) {
  try {
    const got = await send("Runtime.evaluate", params);
    return got.result?.value ?? fallback;
  } catch (error) {
    if (error instanceof CdpError && LOST_CONTEXT.test(error.message)) return fallback;
    throw error;
  }
}

// Read `state` every `stepMs` until a booting page says done or a plain one holds a non-empty size; the last read.
export async function settle(state, stepMs, ceilingMs) {
  let previous = await state();
  for (let waited = 0; waited < ceilingMs; waited += stepMs) {
    if (previous.booting && previous.done) break;
    await new Promise((resolve) => setTimeout(resolve, stepMs));
    const now = await state();
    if (!now.booting && !previous.booting && now.n === previous.n && now.n > 0) {
      return now;
    }
    previous = now;
  }
  return previous;
}
