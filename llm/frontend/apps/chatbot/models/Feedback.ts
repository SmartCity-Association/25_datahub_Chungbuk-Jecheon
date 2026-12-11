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

import {
  FeedbackCreate,
  FeedbackListResponse,
  FeedbackResponse,
  HTTPValidationError,
} from "./data-contracts";
import { ContentType, HttpClient, RequestParams } from "./http-client";

export class Feedback<
  SecurityDataType = unknown,
> extends HttpClient<SecurityDataType> {
  /**
   * @description 답변 피드백 — UPSERT (idempotent per (message_id, user_id)). Plan 007 D-6: * 같은 ``(message_id, user_id)`` 조합으로 두 번째 호출이 오면 기존 row 의 ``rating`` / ``comment`` / ``created_at`` 가 갱신된다 (한 user 가 자기 의견을 바꾸는 시나리오 = 1행 유지). * 응답 코드: 신규 INSERT → 201, 기존 row UPDATE → 200. PostgreSQL 의 ``xmax = 0`` trick 으로 fresh-INSERT 인지 판별. (xmax 는 row 가 update 되었거나 lock 된 경우 그 transaction id 를 들고 있고, 새로 만들어진 row 는 0 이다.) * 미존재 message OR 타인 소유 message → 404 (Plan 007 D-3).
   *
   * @tags feedback
   * @name CreateFeedbackFeedbackPost
   * @summary Create Feedback
   * @request POST:/feedback
   * @secure
   */
  createFeedbackFeedbackPost = (
    data: FeedbackCreate,
    params: RequestParams = {},
  ) =>
    this.request<FeedbackResponse, HTTPValidationError>({
      path: `/feedback`,
      method: "POST",
      body: data,
      secure: true,
      type: ContentType.Json,
      format: "json",
      ...params,
    });
  /**
   * @description 대화 세션의 피드백 목록 조회 (created_at DESC, page/size 페이지네이션). Plan 006 D-3: ``feedbacks`` 에는 session_id 가 없어 ChatMessage JOIN. Plan 007 D-3: 미존재 OR 타인 소유 cid → 404.
   *
   * @tags feedback
   * @name ListFeedbackFeedbackConversationIdGet
   * @summary List Feedback
   * @request GET:/feedback/{conversation_id}
   * @secure
   */
  listFeedbackFeedbackConversationIdGet = (
    conversationId: string,
    query?: {
      /**
       * Page
       * @min 1
       * @default 1
       */
      page?: number;
      /**
       * Size
       * @min 1
       * @max 100
       * @default 20
       */
      size?: number;
    },
    params: RequestParams = {},
  ) =>
    this.request<FeedbackListResponse, HTTPValidationError>({
      path: `/feedback/${conversationId}`,
      method: "GET",
      query: query,
      secure: true,
      format: "json",
      ...params,
    });
}
