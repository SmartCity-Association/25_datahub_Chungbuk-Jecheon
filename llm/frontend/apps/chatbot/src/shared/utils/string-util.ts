export const toLowercase = <T extends string>(value: T): Lowercase<T> => {
  return value.toLowerCase() as Lowercase<T>;
};

export const toUppercase = <T extends string>(value: T): Uppercase<T> => {
  return value.toUpperCase() as Uppercase<T>;
};
