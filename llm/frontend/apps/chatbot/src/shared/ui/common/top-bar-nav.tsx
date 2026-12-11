import { Menu, MoreHorizontal } from 'lucide-react'

interface TopBarProps {
  title?: string
  onMenuClick?: () => void
}

export function TopBar({ title, onMenuClick }: TopBarProps) {
  return (
    <>
      {title ? (
        <header className="flex h-[52px] shrink-0 items-center justify-between border-b border-[#f0f0f0] bg-white px-7">
          <button className="md:hidden" onClick={onMenuClick}>
            <Menu className="text-muted-foreground size-4" />
          </button>

          <div className="text-foreground text-[14px] font-medium tracking-tight">
            {title ?? '새 대화'}
          </div>
          <button className="text-muted-foreground hover:bg-muted flex size-7 items-center justify-center rounded-md">
            <MoreHorizontal className="h-[15px] w-[15px]" />
          </button>
        </header>
      ) : null}
    </>
  )
}
