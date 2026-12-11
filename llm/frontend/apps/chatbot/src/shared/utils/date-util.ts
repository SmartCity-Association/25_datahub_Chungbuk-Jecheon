import { addDays, format, isValid, parse, type DateArg } from 'date-fns'

import { dateConfig } from '@/shared/constants/date.config'

export const formatDateYmd = (date: DateArg<Date>): string => {
  return format(date, 'yyyy-MM-dd')
}

export const parseDateYmd = (date: string): Date | null => {
  try {
    return parse(date, 'yyyy-MM-dd', new Date())
  } catch (error) {
    return null
  }
}

export const isEqualDateYmd = (
  date1: DateArg<Date> | undefined,
  date2: DateArg<Date> | undefined
): boolean => {
  if (!date1 || !date2 || !isValid(date1) || !isValid(date2)) {
    return false
  }

  return formatDateYmd(date1) === formatDateYmd(date2)
}

export const isValidDateYmd = (date: unknown): date is string | number | Date => {
  return isValid(parseDateYmd(String(date)))
}

export const getDatePeriodSign = (period: DatePeriod): DatePeriodSign => {
  return period.startsWith('-') ? -1 : 1
}

export const getDatePeriodValue = (period: DatePeriod): DatePeriodValue => {
  return Number(period.match(/\d+/)?.[0])
}

export const getDatePeriodUnit = (period: DatePeriod): DatePeriodUnit => {
  return period.match(/[dwmy]/)?.[0] as DatePeriodUnit
}

export const splitDatePeriod = (
  period: DatePeriod
): [DatePeriodSign, DatePeriodValue, DatePeriodUnit] => {
  return [getDatePeriodSign(period), getDatePeriodValue(period), getDatePeriodUnit(period)]
}

export const addDatePeriod = (date: DateArg<Date>, period: DatePeriod): Date => {
  const [sign, value, unit] = splitDatePeriod(period)

  const addDate = dateConfig.period[unit].adder

  return addDays(addDate(date, value * sign), sign * -1)
}
