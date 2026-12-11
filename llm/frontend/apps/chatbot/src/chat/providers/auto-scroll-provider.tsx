import {
  createContext,
  forwardRef,
  useCallback,
  useContext,
  useEffect,
  useImperativeHandle,
  useRef,
  type ConsumerProps,
  type PropsWithChildren,
} from 'react'

import * as ScrollAreaPrimitive from '@radix-ui/react-scroll-area'
import { ArrowDown } from 'lucide-react'
import { AnimatePresence, motion, useMotionValueEvent, useScroll } from 'motion/react'
import { useInView } from 'react-intersection-observer'

import { cn } from '@/shared/utils/utils'

export type AutoScrollContextValue = {
  isBottomEndReached?: boolean
  scrollToBottomEnd: (options?: ScrollToOptions) => void
  switchAutoScroll: (enabled: boolean) => void
}

const AutoScrollContext = createContext<AutoScrollContextValue>({
  isBottomEndReached: undefined,
  scrollToBottomEnd: () => {},
  switchAutoScroll: () => {},
})

export type AutoScrollProviderRef = {
  scrollToBottomEnd: (options?: Pick<ScrollToOptions, 'behavior'>) => void
  scrollToFragment: (hash: string, options?: Pick<ScrollToOptions, 'behavior'>) => void
  switchAutoScroll: (enabled: boolean) => void
}

export type AutoScrollProviderProps = {
  floatingButtonConfig?: {
    scrollBehavior?: ScrollBehavior
    className?: string
  }
  className?: string
  enabled?: boolean
  onTopReached?: () => void
}

export const AutoScrollProvider = forwardRef<
  AutoScrollProviderRef,
  PropsWithChildren<AutoScrollProviderProps>
>(({ children, floatingButtonConfig, enabled = true, className, onTopReached }, ref) => {
  const containerRef = useRef<HTMLDivElement>(null)
  const contentRef = useRef<HTMLDivElement>(null)
  const autoScrollRef = useRef(enabled)
  const scrollingRef = useRef(false)
  const scrollDirectionRef = useRef<'up' | 'down'>()

  const scrollToBottomEnd = useCallback((options?: Pick<ScrollToOptions, 'behavior'>): void => {
    const behavior = options?.behavior ?? 'auto'

    const contentHeight = contentRef.current?.clientHeight ?? 0
    const containerHeight = containerRef.current?.clientHeight ?? 0

    scrollingRef.current = behavior === 'smooth' && contentHeight > containerHeight

    containerRef.current?.scrollTo({
      behavior,
      top: containerRef.current?.scrollHeight,
    })
  }, [])

  const scrollToFragment = useCallback(
    (hash: string, options?: Pick<ScrollToOptions, 'behavior'>) => {
      const targetElement = document.getElementById(hash.replace('#', ''))

      if (targetElement) {
        containerRef.current?.scrollTo({
          behavior: options?.behavior,
          top: targetElement.getBoundingClientRect().top - 60 - 28, // -60px: top bar, -28px: parent padding
        })
      }
    },
    []
  )

  const switchAutoScroll = useCallback((enabled: boolean) => {
    autoScrollRef.current = enabled
  }, [])

  const [anchorRef, isBottomEndReached] = useInView({
    onChange: (inView) => {
      if (inView) {
        switchAutoScroll(enabled)
        scrollingRef.current = false
      }
    },
  })

  const [topAnchorRef] = useInView({
    onChange: (inView) => {
      if (inView) {
        onTopReached?.()
      }
    },
  })

  const { scrollY } = useScroll({ container: containerRef, axis: 'y' })

  useMotionValueEvent(scrollY, 'change', (currentScrollPosition) => {
    const previousScrollPosition = scrollY.getPrevious() ?? 0
    const previousScrollDirection = scrollDirectionRef.current

    const isCurrentScrollPositive = currentScrollPosition > 0
    const currentScrollDirection = currentScrollPosition < previousScrollPosition ? 'up' : 'down'

    if (
      isCurrentScrollPositive &&
      previousScrollDirection === 'up' &&
      currentScrollDirection === 'up'
    ) {
      switchAutoScroll(false)
    }

    scrollDirectionRef.current = currentScrollDirection
  })

  useImperativeHandle(
    ref,
    () => ({
      scrollToBottomEnd,
      scrollToFragment,
      switchAutoScroll,
    }),
    [scrollToBottomEnd, scrollToFragment, switchAutoScroll]
  )

  useEffect(() => {
    if (contentRef.current) {
      const resizeObserver = new ResizeObserver(() => {
        if (autoScrollRef.current && !scrollingRef.current) {
          scrollToBottomEnd({ behavior: 'instant' })
        }
      })

      resizeObserver.observe(contentRef.current)

      return () => {
        resizeObserver.disconnect()
      }
    }
  }, [scrollToBottomEnd])

  return (
    <AutoScrollContext.Provider
      value={{
        isBottomEndReached,
        scrollToBottomEnd,
        switchAutoScroll,
      }}
    >
      <ScrollAreaPrimitive.Root className={cn('relative h-full w-full overflow-hidden', className)}>
        <ScrollAreaPrimitive.Viewport
          ref={containerRef}
          className="size-full scroll-smooth rounded-[inherit]"
        >
          <div ref={contentRef} className="-mt-px flex min-h-full flex-col">
            <div ref={topAnchorRef} className="h-px w-full" />
            {children}
          </div>
          <div ref={anchorRef} className="h-px" />
        </ScrollAreaPrimitive.Viewport>

        <ScrollBar />
        <ScrollAreaPrimitive.Corner />

        <AnimatePresence>
          {!isBottomEndReached && !scrollingRef.current && (
            <AutoScrollFloatingButton
              onClick={() => {
                scrollToBottomEnd({
                  behavior: floatingButtonConfig?.scrollBehavior ?? 'smooth',
                })
                switchAutoScroll(true)
              }}
              className={floatingButtonConfig?.className}
            />
          )}
        </AnimatePresence>
      </ScrollAreaPrimitive.Root>
    </AutoScrollContext.Provider>
  )
})

AutoScrollProvider.displayName = 'AutoScrollProvider'

export const AutoScrollConsumer = (props: ConsumerProps<AutoScrollContextValue>) => {
  return <AutoScrollContext.Consumer {...props} />
}

export const useAutoScroll = () => useContext(AutoScrollContext)

export type AutoScrollFloatingButtonProps = {
  onClick?: React.MouseEventHandler<HTMLButtonElement>
  className?: string
}

export const AutoScrollFloatingButton = ({ onClick, className }: AutoScrollFloatingButtonProps) => {
  return (
    <motion.button
      initial={{ opacity: 0, scale: 0.8 }}
      animate={{ opacity: 1, scale: 1 }}
      exit={{ opacity: 0, scale: 0.8 }}
      transition={{
        type: 'tween',
        ease: 'easeOut',
        duration: 0.15,
      }}
      className={cn(
        'border-border/60 bg-card text-primary/80 hover:bg-accent absolute bottom-36 left-1/2 z-40 flex h-8 w-8 -translate-x-1/2 items-center justify-center rounded-full border shadow-md transition-all active:scale-95',
        className
      )}
      onClick={onClick}
    >
      <ArrowDown width={18} height={18} />
    </motion.button>
  )
}

function ScrollBar({
  className,
  orientation = 'vertical',
  ...props
}: React.ComponentPropsWithoutRef<typeof ScrollAreaPrimitive.ScrollAreaScrollbar>) {
  return (
    <ScrollAreaPrimitive.ScrollAreaScrollbar
      orientation={orientation}
      className={cn(
        'z-50 flex touch-none select-none transition-colors',
        orientation === 'vertical' && 'h-full w-2 border-l border-l-transparent p-[1px]',
        orientation === 'horizontal' && 'h-2 flex-col border-t border-t-transparent p-[1px]',
        className
      )}
      {...props}
    >
      <ScrollAreaPrimitive.ScrollAreaThumb className="relative flex-1 rounded-full bg-slate-300/50 hover:bg-slate-400/50" />
    </ScrollAreaPrimitive.ScrollAreaScrollbar>
  )
}
