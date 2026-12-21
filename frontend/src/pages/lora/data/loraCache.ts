import { fetchKreaLoras, fetchLoraCovers } from "../../../api/endpoints";

function cached<T>(load: () => Promise<T>) {
  let value: T | undefined;
  let expires = 0;
  let pending: Promise<T> | undefined;
  return (force = false): Promise<T> => {
    if (pending) return pending;
    if (!force && value !== undefined && Date.now() < expires) return Promise.resolve(value);
    pending = load().then((next) => {
      value = next;
      expires = Date.now() + 60_000;
      return next;
    }).finally(() => { pending = undefined; });
    return pending;
  };
}
export const fetchLoraList = cached(fetchKreaLoras);
export const fetchLoraCoverCache = cached(fetchLoraCovers);
