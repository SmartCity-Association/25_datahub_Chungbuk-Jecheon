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

import { HTTPValidationError, QueryRequest } from "./data-contracts";
import { ContentType, HttpClient, RequestParams } from "./http-client";

export class Rag<
  SecurityDataType = unknown,
> extends HttpClient<SecurityDataType> {
  /**
   * @description RAG 질의응답 — rag-worker에 태스크 디스패치
   *
   * @tags rag
   * @name RagQueryRagQueryPost
   * @summary Rag Query
   * @request POST:/rag/query
   * @secure
   */
  ragQueryRagQueryPost = (data: QueryRequest, params: RequestParams = {}) =>
    this.request<any, HTTPValidationError>({
      path: `/rag/query`,
      method: "POST",
      body: data,
      secure: true,
      type: ContentType.Json,
      format: "json",
      ...params,
    });
  /**
   * @description RAG 스트리밍 전용 엔드포인트
   *
   * @tags rag
   * @name RagQueryStreamRagQueryStreamPost
   * @summary Rag Query Stream
   * @request POST:/rag/query/stream
   * @secure
   */
  ragQueryStreamRagQueryStreamPost = (
    data: QueryRequest,
    params: RequestParams = {},
  ) =>
    this.request<any, HTTPValidationError>({
      path: `/rag/query/stream`,
      method: "POST",
      body: data,
      secure: true,
      type: ContentType.Json,
      format: "json",
      ...params,
    });
}
