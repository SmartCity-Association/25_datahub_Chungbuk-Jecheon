import type { IncomingMessage } from 'http';

export const parseJsonBody = <T extends object>(incoming: IncomingMessage): Promise<Partial<T>> => {
  return new Promise((resolve, reject) => {
    let data = '';

    incoming.on('data', (chunk) => (data += chunk));
    incoming.on('end', () => {
      try {
        resolve(JSON.parse(data));
      } catch (err) {
        reject(err);
      }
    });
  });
};

export const extractIncomingHeaders = (incoming: IncomingMessage, headers = new Headers()): Headers => {
  return Object.keys(incoming.headers).reduce((headers, headerKey) => {
    const headerValue = incoming.headers[headerKey];

    if (typeof headerValue === 'string') {
      headers.set(headerKey, headerValue);
    }

    if (Array.isArray(headerValue)) {
      headerValue.forEach((value) => {
        headers.append(headerKey, value);
      });
    }

    return headers;
  }, headers);
};
