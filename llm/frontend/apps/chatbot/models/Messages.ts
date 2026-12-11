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
  HTTPValidationError,
  MessageCreate,
  MessageListResponse,
} from "./data-contracts";
import { ContentType, HttpClient, RequestParams } from "./http-client";

export class Messages<
  SecurityDataType = unknown,
> extends HttpClient<SecurityDataType> {
  /**
   * @description 대화 세션의 메시지 이력 조회 (created_at ASC, page/size). Plan 007 D-3: 미존재 OR 타인 소유 → 404 (구분 안함).
   *
   * @tags messages
   * @name ListMessagesMessagesConversationIdGet
   * @summary List Messages
   * @request GET:/messages/{conversation_id}
   * @secure
   */
  listMessagesMessagesConversationIdGet = (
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
    this.request<MessageListResponse, HTTPValidationError>({
      path: `/messages/${conversationId}`,
      method: "GET",
      query: query,
      secure: true,
      format: "json",
      ...params,
    });
  /**
   * @description 메시지 전송 — 사용자 메시지 INSERT 후 rag-worker 디스패치. Persistence ordering follows Plan 005 D-1: 1. Validate parent session exists AND is owned by ``user`` (Plan 007 D-3 — 404 covers both cases, no dispatch / no INSERT on miss). 2. INSERT user message + bump session.updated_at. 3a. stream=True  → commit user row immediately, return SSE generator backed by Plan 009's :class:`StreamRelay` which drains a Redis Stream until ``done``/``error`` and then INSERTs the assistant row in a fresh session (D-6). 3b. stream=False → wait for worker result (≤120s), INSERT assistant row, return MessageResponse.
   *
   * @tags messages
   * @name SendMessageMessagesConversationIdPost
   * @summary Send Message
   * @request POST:/messages/{conversation_id}
   * @secure
   */
  sendMessageMessagesConversationIdPost = (
    conversationId: string,
    data: MessageCreate,
    params: RequestParams = {},
  ) =>
    this.request<any, HTTPValidationError>({
      path: `/messages/${conversationId}`,
      method: "POST",
      body: data,
      secure: true,
      type: ContentType.Json,
      format: "json",
      ...params,
    });
  /**
   * @description Resume a previously-started SSE stream after client reconnect. Plan 009 D-3: ``Last-Event-ID`` (per the EventSource spec) tells us the last entry the client successfully received; we ``XREAD`` from *just after* that id so the client never sees a duplicate. Plan 009 D-7: if the stream key has been evicted (TTL expired) we raise :class:`StreamGoneError` (HTTP 410) so the client knows to start a brand-new request rather than retry forever. Plan 007 D-3: ownership of the parent conversation is enforced here too — a path-param ``stream_id`` does NOT bypass ACLs.
   *
   * @tags messages
   * @name ResumeStreamMessagesConversationIdStreamStreamIdGet
   * @summary Resume Stream
   * @request GET:/messages/{conversation_id}/stream/{stream_id}
   * @secure
   */
  resumeStreamMessagesConversationIdStreamStreamIdGet = (
    conversationId: string,
    streamId: string,
    params: RequestParams = {},
  ) =>
    this.request<any, HTTPValidationError>({
      path: `/messages/${conversationId}/stream/${streamId}`,
      method: "GET",
      secure: true,
      format: "json",
      ...params,
    });
}
