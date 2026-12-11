export const isNil = <T extends primitive>(value: T | nil): value is nil => {
  return value == null;
};

export const isNotNil = <T extends primitive>(value: T | nil): value is T => !isNil(value);

export const isEmpty = <T extends primitive | Array<primitive>>(value: T | nil): value is nil => {
  if (isNil(value)) {
    return true;
  }

  if (typeof value === 'string') {
    return value.length === 0;
  }

  if (typeof value === 'object') {
    return Object.keys(value).length === 0;
  }

  if (Array.isArray(value)) {
    return value.length === 0;
  }

  return false;
};

export const isNotEmpty = <T extends primitive | Array<primitive>>(value: T | nil): value is T => !isEmpty(value);
