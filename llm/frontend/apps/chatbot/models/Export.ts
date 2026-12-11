/* eslint-disable */
/* tslint:disable */
// @ts-nocheck
/*
 * ---------------------------------------------------------------
 * ## THIS FILE WAS GENERATED VIA SWAGGER-TYPESCRIPT-API        ##
 * ##                                                           ##
 * ## AUTHOR: acacode                                           ##
 * ## SOURCE: https://github.com/acacode/swagger-typescript-api ##
 * ---------------------------------------------------------------
 */

import { ExportFormat, HTTPValidationError } from "./data-contracts";
import { HttpClient, RequestParams } from "./http-client";

export class Export<
  SecurityDataType = unknown,
> extends HttpClient<SecurityDataType> {
  /**
   * @description 대화 내보내기 — text 즉시 / pdf 는 Plan 006.5 까지 501. Plan 006 D-4: PDF 본문 구현은 WeasyPrint/reportlab 라이브러리 선정 + 한국어 폰트 번들링 + Dockerfile 변경이 본 plan 보다 큰 작업이라 별도 plan (006.5) 으로 분리. ``?format=pdf`` 는 RFC 9110 의 "501 Not Implemented" 의미와 정확히 일치하므로 422 가 아닌 501 로 응답한다. Plan 007 D-3: 미존재 OR 타인 소유 cid → 404.
   *
   * @tags export
   * @name ExportConversationExportConversationIdGet
   * @summary Export Conversation
   * @request GET:/export/{conversation_id}
   * @secure
   */
  exportConversationExportConversationIdGet = (
    conversationId: string,
    query?: {
      /** @default "text" */
      format?: ExportFormat;
    },
    params: RequestParams = {},
  ) =>
    this.request<any, HTTPValidationError>({
      path: `/export/${conversationId}`,
      method: "GET",
      query: query,
      secure: true,
      format: "json",
      ...params,
    });
}
