import clsx from 'clsx';

import LoadingIcon from '@/assets/icon/loading.svg';

export type ChatPrepareLoadingProps = {
  text?: string;
  isStreaming: boolean;
};

export const ChatPrepareLoading = ({ text = '', isStreaming }: ChatPrepareLoadingProps) => {
  return (
    <div className="flex items-center gap-3">
      <LoadingIcon className={clsx('size-9', isStreaming && 'animate-spin-slow')} />
      <div className="space-y-0.5">
        <p
          className={clsx(
            'max-w-[384px] whitespace-pre-wrap break-all font-medium text-[#333333] 2xl:max-w-[464px]',
            isStreaming && 'animate-text-fade-gradient',
          )}
        >
          {text}
        </p>
        <p className="text-[13px] text-gray-500">잠시 후 결과가 표시됩니다.</p>
      </div>
    </div>
  );
};
