# 1.0.0 (2026-11-27)


### Bug Fixes

* **bugs:** stop request when cutting the chat ([19fe2da](http://forgejo:3000/default/pydantic-ai-starter/commit/19fe2da227330e210113f4fa527252eb350e975b))
* **cors:** allow only JSOn ([e04820e](http://forgejo:3000/default/pydantic-ai-starter/commit/e04820eb9affbad4004d0b116867a7f4cc93cb31))
* **deps:** align oxlint and eslint-plugin-oxlint lockstep majors ([fcbd4db](http://forgejo:3000/default/pydantic-ai-starter/commit/fcbd4db0dcc64582e08f58a195c9f76d3bf1e92c))
* **frontend:** fix frontend with new routes ([ea4cbc2](http://forgejo:3000/default/pydantic-ai-starter/commit/ea4cbc225d89311b2087651d0d5112a9b74c2dfb))
* **research:** enable reliable SearXNG engines and surface unresponsive engines in no_results ([52c8ac1](http://forgejo:3000/default/pydantic-ai-starter/commit/52c8ac1558402b38c14f8e74bbecdbba276d9686))


### Features

* **agents:** create search agent, shopping and travel agent ([343d5d5](http://forgejo:3000/default/pydantic-ai-starter/commit/343d5d512a2cfe88d7deb4f8a3f7a6bda9fed3c6))
* **api:** retrieve real models information from provider ([08148c5](http://forgejo:3000/default/pydantic-ai-starter/commit/08148c525723c5f0097bd523c715e10a6dfb3011))
* **backend-api:** compose one /api root router and thin route modules ([334ddf6](http://forgejo:3000/default/pydantic-ai-starter/commit/334ddf6f4bf51d2135947781a12916033d78c924))
* **backend-http:** declare per-feature payload boundary models at the HTTP boundary ([73e59a4](http://forgejo:3000/default/pydantic-ai-starter/commit/73e59a42a4a86e39a2bcc3a7a8a44cf17dba3cfa))
* **backend-lifecycle:** resolve configuration once at startup and own the httpx client in a lifespan ([a62049b](http://forgejo:3000/default/pydantic-ai-starter/commit/a62049bcf0cb5eb9aa38e14d1a460ec5f1bd5066))
* **backend-ports:** keep the agent SDK out of application ports and centralize ports in application/ports.py ([26edffa](http://forgejo:3000/default/pydantic-ai-starter/commit/26edffa9b5a4679ec33540599c57f4cd55d26b27))
* **backend:** load settings once through a pydantic-settings model ([6dbe16f](http://forgejo:3000/default/pydantic-ai-starter/commit/6dbe16f12516fb9df6900551c0039cf0ecfb76ff))
* **chat-ui:** walk ask-user questions one at a time and send all answers in one message ([82a750d](http://forgejo:3000/default/pydantic-ai-starter/commit/82a750dc0d55b1d47a05c7bcb85110a75983ff43))
* **chat:** dynamic header follows the per-session model ([c6a9b42](http://forgejo:3000/default/pydantic-ai-starter/commit/c6a9b4291df1841d52c0ff41935803837082bfa2))
* **deps:** upgrade the AI SDK to v7 (@ai-sdk/vue v4, lockstep) ([4ebd152](http://forgejo:3000/default/pydantic-ai-starter/commit/4ebd152f5700a9c2336c94ded5e6842d5d0142a0))
* **deps:** upgrade the test tooling (vitest 5, jsdom 31, @types/node 26) ([4c71fc4](http://forgejo:3000/default/pydantic-ai-starter/commit/4c71fc47439b84dd56938c8fb3d0bb21bb0fe854))
* **deps:** upgrade zod to v4 ([5e944c7](http://forgejo:3000/default/pydantic-ai-starter/commit/5e944c768eeffbb0c584bfd209c095f90ad10ce0))
* **docker:** prepare production ready docker image ([9fb8c2a](http://forgejo:3000/default/pydantic-ai-starter/commit/9fb8c2aa68145a104e40fc4a0630fca36df023e7))
* **provider:** automatic discovery ([d3f68c9](http://forgejo:3000/default/pydantic-ai-starter/commit/d3f68c9c24632f814ce40f148aeafe3accf19a93))
* **questions:** improve the question tools ([984a00b](http://forgejo:3000/default/pydantic-ai-starter/commit/984a00b0f44833c60741750ddddcc015e5393c9b))
* **ui:** rebuild ask-user form on shadcn-vue field primitives ([d981bf3](http://forgejo:3000/default/pydantic-ai-starter/commit/d981bf3a70258295fc36ffa805d8fa7aeb40699b))
* **ui:** rebuild chat composer on shadcn-vue prompt input pattern ([67efee3](http://forgejo:3000/default/pydantic-ai-starter/commit/67efee353948e6a011950d60c2e68aeca6fb26de))
* **ui:** rebuild specialist panels and sources on shadcn-vue subagent patterns ([aa76212](http://forgejo:3000/default/pydantic-ai-starter/commit/aa762120ff935ce00ebcf318e82a99e558cb38b5))
* **ui:** render delegated specialist runs inline in the chat thread ([307adcc](http://forgejo:3000/default/pydantic-ai-starter/commit/307adccbd7e990554b8de1921eb68c69802d6073))
* **ui:** render tool calls and reasoning as shadcn-vue trace rows ([1abfac2](http://forgejo:3000/default/pydantic-ai-starter/commit/1abfac2c6f82db0f262aa938f578ce55cba05021))
* **ui:** replace inline model picker with shadcn-vue model selector ([130b868](http://forgejo:3000/default/pydantic-ai-starter/commit/130b868c4a835d73ab71ac247b2139717d3b37fc))
* **ui:** rework application design ([9adee46](http://forgejo:3000/default/pydantic-ai-starter/commit/9adee46d14658e10f8816907ab6591a8783bb13d))
* **upload:** allow file uploading based on model capacities ([d354927](http://forgejo:3000/default/pydantic-ai-starter/commit/d354927a6302eadad9d2de70e52f847380b93526))
* **web-research:** use Pydantic DuckDuckGo search and keep shopping on SearXNG ([332e955](http://forgejo:3000/default/pydantic-ai-starter/commit/332e95588799fd9bfe40c33bc54a0240aad918ae))
