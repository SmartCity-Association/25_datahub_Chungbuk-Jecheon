import trim from 'lodash/trim';

export const normalizeFileExtension = (extension: string): string => {
  return trim(extension, ' .').toLowerCase();
};

// 파일 용량 단위 변환 (base bytes)
export const formatFileSize = (bytes: number, separator: string = ' ', decimal: number = 1): string => {
  if (bytes === 0) return '0 bytes';

  const k = 1024;
  const sizes = ['bytes', 'KB', 'MB', 'GB', 'TB'];
  const i = Math.min(Math.floor(Math.log(bytes) / Math.log(k)), 4);

  const value = parseFloat((bytes / Math.pow(k, i)).toFixed(decimal));

  return `${value}${separator}${sizes[i]}`;
};

export const splitFilename = (filename: string): [string, string] => {
  const dotIdx = filename.lastIndexOf('.');

  return dotIdx < 0 ? [filename, ''] : [filename.slice(0, dotIdx), filename.slice(dotIdx + 1)];
};
