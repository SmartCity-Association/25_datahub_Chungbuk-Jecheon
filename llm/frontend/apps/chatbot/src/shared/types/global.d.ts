export {};

declare global {
  type NonNullableProps<T, K extends keyof T> = T & { [P in K]-?: NonNullable<T[P]> };
  type Nested<T> = T | Nested<T>[];
  type primitive = string | number | boolean;
  type nil = null | undefined;
  type DatePeriodUnit = 'd' | 'w' | 'm' | 'y';
  type DatePeriodSign = 1 | -1;
  type DatePeriodValue = number;
  type DatePeriod = string;
}
