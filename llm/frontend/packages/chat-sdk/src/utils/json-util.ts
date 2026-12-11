export const safeParse = <T = any>(json: string | object): T | undefined => {
  try {
    return typeof json === 'string' ? JSON.parse(json) : (json as T);
  } catch (err) {
    return;
  }
};
