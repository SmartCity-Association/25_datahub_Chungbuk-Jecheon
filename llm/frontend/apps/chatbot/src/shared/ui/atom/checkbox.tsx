import * as React from 'react'

import * as CheckboxPrimitive from '@radix-ui/react-checkbox'
import { cva, type VariantProps } from 'class-variance-authority'
import { Check } from 'lucide-react'

import { cn } from '@/shared/utils/utils'


const checkboxVariants = cva(
  'border-primary/50 data-[state=checked]:bg-primary data-[state=checked]:text-primary-foreground peer grid shrink-0 place-content-center rounded-[2px] border shadow focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-50',
  {
    variants: {
      size: {
        xs: 'size-3',
        sm: 'size-[13px]',
        md: 'size-4',
        lg: 'size-[18px]',
      },
    },
    defaultVariants: {
      size: 'md',
    },
  }
)

const Checkbox = React.forwardRef<
  React.ElementRef<typeof CheckboxPrimitive.Root>,
  React.ComponentPropsWithoutRef<typeof CheckboxPrimitive.Root> &
    VariantProps<typeof checkboxVariants>
>(({ className, size = 'md', ...props }, ref) => (
  <CheckboxPrimitive.Root
    ref={ref}
    className={cn(checkboxVariants({ size, className }), className)}
    {...props}
  >
    <CheckboxPrimitive.Indicator className={cn('grid place-content-center text-current')}>
      <Check
        className={cn({
          'h-[5px] w-[7px]': size === 'xs',
          'h-1.5 w-2': size === 'sm',
          'h-2 w-2.5': size === 'md',
          'h-[9px] w-[11px]': size === 'lg',
        })}
      />
    </CheckboxPrimitive.Indicator>
  </CheckboxPrimitive.Root>
))
Checkbox.displayName = CheckboxPrimitive.Root.displayName

export { Checkbox }
