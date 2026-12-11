import React from 'react'

import { Toaster as Sonner, ToasterProps } from 'sonner'
const Toaster = ({ ...props }: ToasterProps) => {
  return (
    <Sonner
      theme="light"
      className="toaster group"
      style={
        {
          '--normal-bg': 'rgb(var(--popover))',
          '--normal-text': 'rgb(var(--popover-foreground))',
          '--normal-border': 'rgb(var(--border))',
        } as React.CSSProperties
      }
      toastOptions={{
        className: '',
        classNames: {
          title: '!text-gray-500',
          info: '[&_[data-icon]]:text-primary',
          success: '[&_[data-icon]]:text-green-500',
          warning: '[&_[data-icon]]:text-yellow-500',
          error: '[&_[data-icon]]:text-red-500',
          loading: '[&_[data-icon]]:text-gray-500',
        },
      }}
      expand
      richColors
      {...props}
    />
  )
}

export { Toaster }
