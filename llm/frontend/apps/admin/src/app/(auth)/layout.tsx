import React from 'react'

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="bg-surface text-ink flex h-screen w-screen items-center justify-center">
      {children}
    </div>
  )
}
