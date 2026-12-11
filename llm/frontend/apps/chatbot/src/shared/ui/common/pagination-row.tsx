import clsx from 'clsx'
import range from 'lodash/range'

import {
  Pagination,
  PaginationContent,
  PaginationFirst,
  PaginationItem,
  PaginationLast,
  PaginationLink,
  PaginationNext,
  PaginationPrevious,
} from '@/shared/ui/atom/pagination'

export type PaginationRowProps = {
  page: number
  perPage: number
  perGroup?: number
  totalCount?: number
  onPageChange?: (page: number) => void
  className?: string
}

export const PaginationRow = ({
  page,
  perPage,
  perGroup = 10,
  totalCount,
  onPageChange,
  className,
}: PaginationRowProps) => {
  if (!totalCount) {
    return
  }

  const pageCount = Math.ceil(totalCount / perPage)
  const group = Math.ceil(page / perGroup)
  const prevGroupPage = Math.max(page - perGroup, 1)
  const nextGroupPage = Math.min(page + perGroup, pageCount)

  return (
    <Pagination className={className}>
      <PaginationContent>
        <PaginationItem>
          <PaginationFirst
            isActive={prevGroupPage >= 1 && page > 1}
            onClick={() => {
              if (prevGroupPage >= 1 && page > 1) {
                onPageChange?.(prevGroupPage)
              }
            }}
          />
        </PaginationItem>
        <PaginationItem>
          <PaginationPrevious
            isActive={page > 1}
            onClick={() => {
              if (page > 1) {
                onPageChange?.(page - 1)
              }
            }}
          />
        </PaginationItem>

        {range(0, pageCount)
          .slice((group - 1) * perGroup, group * perGroup)
          .map((index) => {
            const pageNo = index + 1
            const isActive = pageNo === page

            return (
              <PaginationItem key={pageNo}>
                <PaginationLink
                  onClick={() => {
                    if (!isActive) {
                      onPageChange?.(pageNo)
                    }
                  }}
                  isActive={isActive}
                  variant={isActive ? 'default' : 'ghost'}
                  className={clsx(
                    'h-8 w-full min-w-8 px-1',
                    isActive ? 'cursor-default' : 'cursor-pointer'
                  )}
                >
                  {pageNo}
                </PaginationLink>
              </PaginationItem>
            )
          })}

        <PaginationItem>
          <PaginationNext
            isActive={page < pageCount}
            onClick={() => {
              if (page < pageCount) {
                onPageChange?.(page + 1)
              }
            }}
          />
        </PaginationItem>
        <PaginationItem>
          <PaginationLast
            isActive={nextGroupPage <= pageCount && page < pageCount}
            onClick={() => {
              if (nextGroupPage <= pageCount && page < pageCount) {
                onPageChange?.(nextGroupPage)
              }
            }}
          />
        </PaginationItem>
      </PaginationContent>
    </Pagination>
  )
}
