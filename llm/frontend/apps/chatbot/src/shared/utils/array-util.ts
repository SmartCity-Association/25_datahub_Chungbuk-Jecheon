export const arrayDeduplicate = <T extends { id: string }>(targets: T[], others: T[]): T[] => {
  return targets.filter((target) => !others.some(({ id }) => id === target.id));
};

export const arraySum = (array: number[]): number => {
  return array.reduce((acc, cur) => acc + cur, 0);
};

function deepEqual(a: unknown, b: unknown): boolean {
  if (Object.is(a, b)) return true;
  if (typeof a !== 'object' || typeof b !== 'object' || a === null || b === null) return false;
  if (Array.isArray(a) !== Array.isArray(b)) return false;

  const keysA = Object.keys(a as object);
  const keysB = Object.keys(b as object);
  if (keysA.length !== keysB.length) return false;

  return keysA.every((key) =>
    deepEqual((a as Record<string, unknown>)[key], (b as Record<string, unknown>)[key])
  );
}

export const isArrayEqual = <T>(
  arr1: T[],
  arr2: T[],
  comparator: (value1: T, value2: T) => boolean = deepEqual as (v1: T, v2: T) => boolean,
): boolean => {
  return arr1.length === arr2.length && arr1.every((item, index) => comparator(item, arr2[index]));
};
