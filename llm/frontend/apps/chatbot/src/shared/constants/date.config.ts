import { addDays, addMonths, addWeeks, addYears, type DateArg } from 'date-fns';

export const dateConfig = {
  period: {
    d: {
      adder: addDays,
    },
    w: {
      adder: addWeeks,
    },
    m: {
      adder: addMonths,
    },
    y: {
      adder: addYears,
    },
  } satisfies Record<
    DatePeriodUnit,
    {
      adder: (date: DateArg<Date>, value: number) => Date;
    }
  >,
};
