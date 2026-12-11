import { useState } from 'react'

import clsx from 'clsx'
import { format } from 'date-fns'
import { ko } from 'date-fns/locale'
import { CalendarDaysIcon } from 'lucide-react'

import { Button } from '@/shared/ui/atom/button'
import { Calendar } from '@/shared/ui/atom/calendar'
import { Popover, PopoverContent, PopoverTrigger } from '@/shared/ui/atom/popover'
import { cn } from '@/shared/utils/utils'


import type { DateRange, OnSelectHandler, PropsRange, PropsSingle } from 'react-day-picker'

export type SingleDatePickerProps = {
  value?: Date
  onSelect?: OnSelectHandler<Date | undefined>
  placeholder?: string
  disabled?: boolean
  calendarProps?: Partial<PropsSingle>
}

const SingleDatePicker = ({
  value,
  onSelect,
  placeholder,
  disabled,
  calendarProps,
}: SingleDatePickerProps) => {
  const [isOpen, setIsOpen] = useState(false)

  return (
    <Popover open={isOpen} onOpenChange={setIsOpen} modal>
      <PopoverTrigger asChild>
        <Button
          variant="outline"
          className={cn(
            'w-40 items-center justify-start text-left',
            'border-input rounded-md bg-white font-normal',
            'hover:bg-accent/5 disabled:border-gray-200 disabled:bg-gray-100 disabled:text-gray-300'
          )}
          disabled={disabled}
        >
          {!disabled && <CalendarDaysIcon size={14} color="currentColor" />}
          {value ? (
            <span className={clsx(disabled ? 'text-gray-400' : 'text-gray-950')}>
              {format(value, 'yyyy-MM-dd')}
            </span>
          ) : (
            <span className={clsx(disabled ? 'text-gray-300/80' : 'text-gray-400/80')}>
              {placeholder}
            </span>
          )}
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-auto overflow-hidden px-2 py-1.5">
        <Calendar
          mode="single"
          locale={ko}
          selected={value}
          onSelect={(...args) => {
            setIsOpen(false)

            onSelect?.(...args)
          }}
          // eslint-disable-next-line jsx-a11y/no-autofocus
          autoFocus
          {...calendarProps}
        />
      </PopoverContent>
    </Popover>
  )
}

export type RangeDatePickerProps = {
  value?: DateRange
  fieldKey: keyof DateRange | 'none'
  onSelect?: OnSelectHandler<DateRange | undefined>
  onOpenChange?: (open: boolean) => void
  placeholder?: string
  disabled?: boolean
  calendarProps?: Partial<PropsRange>
}

const RangeDatePicker = ({
  value,
  fieldKey,
  onSelect,
  onOpenChange,
  placeholder,
  disabled,
  calendarProps,
}: RangeDatePickerProps) => {
  const [isOpen, setIsOpen] = useState(false)

  return (
    <Popover
      open={isOpen}
      onOpenChange={(open) => {
        setIsOpen(open)

        onOpenChange?.(open)
      }}
      modal
    >
      <PopoverTrigger asChild>
        <Button
          variant="outline"
          className={cn(
            'w-40 justify-start px-3 text-left',
            'border-input rounded-md bg-white font-normal',
            'hover:bg-accent/5 disabled:border-gray-200 disabled:bg-gray-100 disabled:text-gray-300'
          )}
          disabled={disabled}
        >
          {!disabled && <CalendarDaysIcon size={14} color="currentColor" />}
          {fieldKey !== 'none' && value?.[fieldKey] ? (
            <span className={clsx('flex-1', disabled ? 'text-gray-400/80' : 'text-primary')}>
              {format(value[fieldKey], 'yyyy-MM-dd')}
            </span>
          ) : (
            <span className={clsx('flex-1', disabled ? 'text-gray-300/80' : 'text-gray-400/80')}>
              {placeholder}
            </span>
          )}
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-auto overflow-hidden px-2 py-1.5">
        <Calendar
          mode="range"
          locale={ko}
          selected={value}
          onSelect={onSelect}
          // eslint-disable-next-line jsx-a11y/no-autofocus
          autoFocus
          {...calendarProps}
        />
      </PopoverContent>
    </Popover>
  )
}

export { RangeDatePicker, SingleDatePicker }
