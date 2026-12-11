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

import { HTTPValidationError } from "./data-contracts";
import { HttpClient, RequestParams } from "./http-client";

export class Health<
  SecurityDataType = unknown,
> extends HttpClient<SecurityDataType> {
  /**
   * No description
   *
   * @tags system
   * @name HealthHealthGet
   * @summary Health
   * @request GET:/health
   */
  healthHealthGet = (params: RequestParams = {}) =>
    this.request<any, any>({
      path: `/health`,
      method: "GET",
      format: "json",
      ...params,
    });
  /**
   * @description DB, Redis 연결까지 확인하는 readiness probe
   *
   * @tags system
   * @name ReadinessHealthReadyGet
   * @summary Readiness
   * @request GET:/health/ready
   */
  readinessHealthReadyGet = (params: RequestParams = {}) =>
    this.request<any, any>({
      path: `/health/ready`,
      method: "GET",
      format: "json",
      ...params,
    });
  /**
   * @description Synchronous ping → returns worker hostname + RTT. Round-trip path: chat-api → Celery(broker db/1) → rag-worker → result(db/2) → chat-api
   *
   * @tags system, system
   * @name WorkerPingHealthWorkerGet
   * @summary Worker Ping
   * @request GET:/health/worker
   */
  workerPingHealthWorkerGet = (
    query?: {
      /** Msg */
      msg?: string | null;
      /**
       * Timeout
       * @min 0.5
       * @max 30
       * @default 5
       */
      timeout?: number;
    },
    params: RequestParams = {},
  ) =>
    this.request<any, HTTPValidationError>({
      path: `/health/worker`,
      method: "GET",
      query: query,
      format: "json",
      ...params,
    });
  /**
   * @description Streaming ping → exercises Redis Pub/Sub relay. Emits SSE events: token → metadata → done
   *
   * @tags system, system
   * @name WorkerPingStreamHealthWorkerStreamGet
   * @summary Worker Ping Stream
   * @request GET:/health/worker/stream
   */
  workerPingStreamHealthWorkerStreamGet = (
    query?: {
      /** Msg */
      msg?: string | null;
    },
    params: RequestParams = {},
  ) =>
    this.request<any, HTTPValidationError>({
      path: `/health/worker/stream`,
      method: "GET",
      query: query,
      format: "json",
      ...params,
    });
}
