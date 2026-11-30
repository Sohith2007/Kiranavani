export async function api(path, options = {}) {
  const {body, ...rest} = options;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 65000);
  try {
    const response = await fetch(`/api${path}`, {...rest, signal: controller.signal,
      headers: body instanceof FormData ? {} : {'Content-Type': 'application/json'},
      body: body == null ? undefined : body instanceof FormData ? body : JSON.stringify(body)});
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const message = Array.isArray(data.detail) ? data.detail.map(e => `${e.loc.at(-1)}: ${e.msg}`).join('; ') : data.detail;
      const error = new Error(message || 'The request could not be completed. Please try again.');
      error.status = response.status; error.code = data.code; throw error;
    }
    return data;
  } catch (error) {
    if (error.name === 'AbortError') throw new Error('The request timed out. Refresh before retrying a payment.');
    throw error;
  } finally { clearTimeout(timeout); }
}
export const money = value => new Intl.NumberFormat('en-IN', {style:'currency', currency:'INR', maximumFractionDigits:2}).format((value || 0)/100);
export const quantity = value => new Intl.NumberFormat('en-IN', {maximumFractionDigits:3}).format((value || 0)/1000);
export function scaled(value, digits = 2) {
  const text = String(value).trim();
  if (!new RegExp(`^\\d+(?:\\.\\d{1,${digits}})?$`).test(text)) throw new Error(`Enter a positive number with at most ${digits} decimal places.`);
  const [whole, fraction = ''] = text.split('.');
  const result = Number(whole) * 10 ** digits + Number(fraction.padEnd(digits, '0'));
  if (!Number.isSafeInteger(result)) throw new Error('That number is too large.');
  return result;
}
export const post = (path, body) => api(path, {method:'POST', body});
export const patch = (path, body) => api(path, {method:'PATCH', body});
