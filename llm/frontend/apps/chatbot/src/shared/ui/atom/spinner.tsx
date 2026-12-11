import React from 'react'

import { cva, type VariantProps } from 'class-variance-authority'

import { cn } from '@/shared/utils/utils'

export const spinnerVariants = cva('', {
  variants: {
    variant: {
      foreground: '',
      background: '',
    },
    size: {
      xs: 'size-3',
      sm: 'size-[18px]',
      md: 'size-9',
    },
  },
  defaultVariants: {
    variant: 'foreground',
    size: 'md',
  },
})

const spinnerAttributes = {
  fill: {
    foreground: '#ffffff',
    background: '#000000',
  },
  opacity: {
    foreground: 0.5,
    background: 0.25,
  },
}

export interface SpinnerProps
  extends React.SVGProps<SVGSVGElement>, VariantProps<typeof spinnerVariants> {}

export const Spinner = ({
  className,
  variant = 'background',
  size = 'md',
  ...props
}: SpinnerProps) => {
  const fill = spinnerAttributes.fill[variant || 'background']
  const opacity = spinnerAttributes.opacity[variant || 'background']

  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      className={cn('animate-spin-fast', spinnerVariants({ variant, size, className }))}
      {...props}
    >
      <path
        fill={fill}
        d="M12,1A11,11,0,1,0,23,12,11,11,0,0,0,12,1Zm0,19a8,8,0,1,1,8-8A8,8,0,0,1,12,20Z"
        opacity={opacity}
      />
      <path
        fill={fill}
        d="M10.14,1.16a11,11,0,0,0-9,8.92A1.59,1.59,0,0,0,2.46,12,1.52,1.52,0,0,0,4.11,10.7a8,8,0,0,1,6.66-6.61A1.42,1.42,0,0,0,12,2.69h0A1.57,1.57,0,0,0,10.14,1.16Z"
      />
      {/* <animateTransform
          attributeName="transform"
          dur="0.75s"
          repeatCount="indefinite"
          type="rotate"
          values="0 12 12;360 12 12"
        /> */}
      {/* </path> */}
    </svg>
  )
}
