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
  ConversationCreate,
  ConversationListResponse,
  ConversationResponse,
  ConversationUpdate,
  HTTPValidationError,
} from "./data-contracts";
import { ContentType, HttpClient, RequestParams } from "./http-client";

export class Conversations<
  SecurityDataType = unknown,
> extends HttpClient<SecurityDataType> {
  /**
   * @description 대화 세션 목록 — 본인 세션만 (admin 은 전체). Plan 007 D-5: 일반 사용자는 자기 ``user_id`` 세션만, ``role=admin`` 은 필터 없이 전체 목록. 페이지네이션 envelope 자체는 동일.
   *
   * @tags conversations
   * @name ListConversationsConversationsGet
   * @summary List Conversations
   * @request GET:/conversations
   * @secure
   */
  listConversationsConversationsGet = (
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
    this.request<ConversationListResponse, HTTPValidationError>({
      path: `/conversations`,
      method: "GET",
      query: query,
      secure: true,
      format: "json",
      ...params,
    });
  /**
   * @description 새 대화 세션 생성 — ``user_id`` 는 토큰의 sub 로 자동 주입 (Plan 007 D-1). Anonymous user 도 동일 흐름 — JWT role 만 다르고 ``user_id`` 컬럼은 늘 채워진다.
   *
   * @tags conversations
   * @name CreateConversationConversationsPost
   * @summary Create Conversation
   * @request POST:/conversations
   * @secure
   */
  createConversationConversationsPost = (
    data: ConversationCreate,
    params: RequestParams = {},
  ) =>
    this.request<ConversationResponse, HTTPValidationError>({
      path: `/conversations`,
      method: "POST",
      body: data,
      secure: true,
      type: ContentType.Json,
      format: "json",
      ...params,
    });
  /**
   * @description 대화 세션 상세 — 미존재 OR 타인 소유 → 404 (Plan 007 D-3).
   *
   * @tags conversations
   * @name GetConversationConversationsConversationIdGet
   * @summary Get Conversation
   * @request GET:/conversations/{conversation_id}
   * @secure
   */
  getConversationConversationsConversationIdGet = (
    conversationId: string,
    params: RequestParams = {},
  ) =>
    this.request<ConversationResponse, HTTPValidationError>({
      path: `/conversations/${conversationId}`,
      method: "GET",
      secure: true,
      format: "json",
      ...params,
    });
  /**
   * @description 대화 세션 제목 수정 — 미존재 OR 타인 소유 → 404.
   *
   * @tags conversations
   * @name UpdateConversationConversationsConversationIdPut
   * @summary Update Conversation
   * @request PUT:/conversations/{conversation_id}
   * @secure
   */
  updateConversationConversationsConversationIdPut = (
    conversationId: string,
    data: ConversationUpdate,
    params: RequestParams = {},
  ) =>
    this.request<ConversationResponse, HTTPValidationError>({
      path: `/conversations/${conversationId}`,
      method: "PUT",
      body: data,
      secure: true,
      type: ContentType.Json,
      format: "json",
      ...params,
    });
  /**
   * @description 대화 세션 삭제 — 미존재 OR 타인 소유 → 404. CASCADE: chat_messages, feedbacks. Plan 017: after the DB row is removed, fire-and-forget a ``rag.cleanup_session`` Celery task so rag-worker can prune the LangGraph Redis checkpoint keyed on this conversation id. The dispatch is wrapped in ``try/except`` so a broker outage never blocks the DELETE 204 — the checkpoint would simply age out via its 24h TTL instead.
   *
   * @tags conversations
   * @name DeleteConversationConversationsConversationIdDelete
   * @summary Delete Conversation
   * @request DELETE:/conversations/{conversation_id}
   * @secure
   */
  deleteConversationConversationsConversationIdDelete = (
    conversationId: string,
    params: RequestParams = {},
  ) =>
    this.request<void, HTTPValidationError>({
      path: `/conversations/${conversationId}`,
      method: "DELETE",
      secure: true,
      ...params,
    });
}
