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

import { TokenResponse } from "./data-contracts";
import { HttpClient, RequestParams } from "./http-client";

export class Auth<
  SecurityDataType = unknown,
> extends HttpClient<SecurityDataType> {
  /**
   * @description Issue a fresh anonymous JWT. No body required — every call mints a brand-new identity. The client is expected to persist the returned ``access_token`` (e.g. localStorage) and present it as ``Authorization: Bearer <token>`` on all subsequent requests. The structured ``anonymous_token_issued`` log line lets analytics count distinct anonymous visitors after the fact (Plan 007 R2 — per-IP rate limiting is the real abuse defence and lands in Plan 008).
   *
   * @tags auth
   * @name IssueAnonymousTokenAuthAnonymousPost
   * @summary Issue Anonymous Token
   * @request POST:/auth/anonymous
   */
  issueAnonymousTokenAuthAnonymousPost = (params: RequestParams = {}) =>
    this.request<TokenResponse, any>({
      path: `/auth/anonymous`,
      method: "POST",
      format: "json",
      ...params,
    });
}
