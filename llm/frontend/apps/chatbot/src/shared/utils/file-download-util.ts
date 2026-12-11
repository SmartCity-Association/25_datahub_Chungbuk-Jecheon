import path from 'path';

import qs from 'qs';

import type { FileDownloadInputDto } from '@/schemas/file/file-schema';

export const makeFileDownloadUrl = (
  type: FileDownloadInputDto['type'],
  filepath: string,
  filename?: string,
): string => {
  return `${path.join('/file', type, filepath)}?${qs.stringify({ filename })}`;
};
