export const requestIdleCallbackSafe =
  typeof requestIdleCallback === 'function'
    ? requestIdleCallback
    : typeof requestAnimationFrame === 'function'
      ? requestAnimationFrame
      : setTimeout;

export const requestAnimationFrameSafe =
  typeof requestAnimationFrame === 'function'
    ? requestAnimationFrame
    : typeof requestIdleCallback === 'function'
      ? requestIdleCallback
      : setTimeout;
