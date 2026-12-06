"""Built-in rule packs. Each rule starts with its default severity.

With auto_packs on (the default), detect_packs() picks packs from the changed
files: by extension, by file name or folder, and by markers in the code
(imports, connection strings, SQL dialect keywords). Projects can also switch
packs on by name in .crisp.toml.
"""

import re
from pathlib import PurePosixPath

# name -> (description, rules)
_PACKS: dict[str, tuple[str, list[str]]] = {
    # ---------------------------------------------------------------- languages
    "java": ("Java", [
        "(critical) Never build SQL, HQL or JPQL by joining strings with input values; use bind parameters.",
        "(critical) Do not deserialize untrusted data with ObjectInputStream, or with Jackson default typing turned on.",
        "(critical) Turn off external entities and DTDs (XXE) in XML parsers that read outside XML: DocumentBuilderFactory, SAXParserFactory, XMLInputFactory, TransformerFactory.",
        "(critical) Do not build file paths from input without normalizing them and checking they stay inside the allowed folder.",
        "(critical) Use SecureRandom, not Random or Math.random(), for tokens, passwords and IDs that must not be guessed.",
        "(important) Use BigDecimal, not double or float, for money and other exact decimal values.",
        "(important) Use the project's logger instead of System.out, System.err or printStackTrace().",
        "(important) Close JDBC connections, statements, result sets, streams and readers with try-with-resources.",
        "(important) Do not catch Exception or Throwable and then ignore it; catch specific exceptions and keep the cause when rethrowing.",
        "(important) Do not change the signature of an existing public or protected method that other code may call; add an overload instead.",
        "(important) Do not run a database query inside a loop over other query results (N+1); fetch the data in one batch.",
        "(important) Shared mutable state (static fields, singletons, Spring beans) must be thread-safe; SimpleDateFormat and HashMap are not.",
        "(important) Compare strings and boxed numbers with equals() or Objects.equals(), never with ==.",
        "(important) Classes that override equals() must also override hashCode().",
        "(suggestion) Return an empty collection or Optional instead of null.",
        "(suggestion) Use parameterized log messages (log.info(\"Saved {}\", id)) instead of string concatenation.",
    ]),
    "kotlin": ("Kotlin", [
        "(critical) Never build SQL by string templates with input values; use bind parameters.",
        "(important) Avoid the !! operator on values that can really be null; handle the null case with ?., ?: or a clear error.",
        "(important) Do not use GlobalScope; launch coroutines in a scope tied to a lifecycle, and do not block threads inside coroutines.",
        "(important) Do not catch CancellationException and swallow it inside coroutines.",
        "(suggestion) Prefer val over var and immutable collections unless mutation is needed.",
        "(suggestion) Use data classes for plain value holders instead of hand-written equals/hashCode.",
    ]),
    "scala": ("Scala", [
        "(critical) Never build SQL by string interpolation with input values; use the library's parameterized queries (Doobie sql\"\", Slick, Anorm parameters).",
        "(important) Do not call .get on Option, Try or Either values that can be empty or failed; use pattern matching, getOrElse or fold.",
        "(important) Do not block inside Futures or effect types (Await.result, Thread.sleep); keep blocking work on a dedicated execution context.",
        "(important) Do not use null; use Option.",
        "(important) Do not use `return` inside lambdas, and avoid throwing exceptions for normal control flow; return Either or Try.",
        "(suggestion) Prefer immutable collections and case classes; keep var to small local scopes.",
    ]),
    "groovy": ("Groovy", [
        "(critical) Do not build SQL with GString interpolation passed to a String parameter; use groovy.sql.Sql with GString or parameters so values are bound.",
        "(critical) Do not run input with Eval, GroovyShell or String.execute().",
        "(important) Add @CompileStatic or @TypeChecked to new classes where dynamic features are not needed.",
        "(important) Do not swallow exceptions in closures; log or rethrow them.",
        "(suggestion) Use the safe navigation operator (?.) instead of nested null checks.",
    ]),
    "dart": ("Dart and Flutter", [
        "(important) Do not use ! on values that can really be null; handle null with ?., ?? or a clear error.",
        "(important) Every Future must be awaited or have its errors handled; do not leave unawaited futures that can fail.",
        "(important) Check `mounted` before using BuildContext or calling setState after an await.",
        "(important) Dispose controllers, streams, focus nodes and animation controllers in dispose().",
        "(important) Do not do heavy work or network calls inside build(); build must be fast and free of side effects.",
        "(critical) Do not store tokens or secrets in SharedPreferences or source code; use secure storage.",
        "(suggestion) Mark widgets and constructors const where possible.",
    ]),
    "objc": ("Objective-C", [
        "(important) Use weak references to self in blocks that are stored or run later (__weak typeof(self) weakSelf) to avoid retain cycles.",
        "(important) Update the UI only on the main thread.",
        "(important) Check NSError out-parameters and return values; do not pass NULL for errors that matter.",
        "(critical) Use format strings with fixed literals; never pass input as the format argument of NSLog or stringWithFormat:.",
        "(important) Store secrets in the Keychain, not in NSUserDefaults or plain files.",
        "(suggestion) Add nullability annotations (nullable, nonnull) to new public headers.",
    ]),
    "dotnet": (".NET platform (C#, ASP.NET, shared by VB.NET and F#)", [
        "(critical) Never build SQL by concatenating or interpolating input into a command string (including FromSqlRaw); use parameters or FromSqlInterpolated.",
        "(critical) Do not use BinaryFormatter, or Json.NET with TypeNameHandling other than None, on untrusted data.",
        "(critical) Controllers and endpoints that change or return protected data must have [Authorize] or an equivalent policy.",
        "(critical) Do not turn off TLS certificate validation (ServerCertificateCustomValidationCallback or ServicePointManager callbacks that return true).",
        "(important) Use decimal, not double or float, for money.",
        "(important) Do not block on async code with .Result, .Wait() or GetAwaiter().GetResult(); await it instead.",
        "(important) Do not use async void except for event handlers.",
        "(important) Pass CancellationToken through async calls that do I/O.",
        "(important) Dispose IDisposable objects (connections, streams, HttpResponseMessage) with using; do not create a new HttpClient per request, use IHttpClientFactory.",
        "(important) Do not catch Exception and ignore it; rethrow with `throw;` to keep the stack trace, not `throw ex;`.",
        "(important) Use ILogger with message templates (\"Saved {Id}\", id) instead of Console.WriteLine or string interpolation.",
        "(suggestion) Respect nullable reference type warnings instead of silencing them with !.",
    ]),
    "vbnet": ("VB.NET", [
        "(important) Turn on Option Strict On and Option Explicit On in new files.",
        "(important) Do not use On Error Resume Next or On Error GoTo; use Try/Catch.",
        "(important) Use AndAlso and OrElse instead of And and Or in conditions, so the right side is skipped when it should be.",
        "(important) Dispose connections, readers and streams with Using blocks.",
        "(suggestion) Avoid late binding on Object; use typed variables.",
    ]),
    "fsharp": ("F#", [
        "(important) Do not use List.head, Option.get or Seq.item on values that can be empty; pattern match or use tryHead/tryItem.",
        "(important) Do not block on async or task workflows with Async.RunSynchronously or .Result inside other async code.",
        "(important) Use Result or Option for expected failures instead of throwing exceptions.",
        "(important) Dispose resources with `use`, not `let`.",
        "(suggestion) Avoid mutable and ref cells outside small local scopes.",
    ]),
    "python": ("Python", [
        "(critical) Never build SQL with f-strings, % or + on input values; use query parameters.",
        "(critical) Do not pass untrusted input to eval, exec, pickle.loads, yaml.load (without SafeLoader) or subprocess with shell=True.",
        "(critical) Do not turn off TLS verification (verify=False, ssl._create_unverified_context).",
        "(critical) Use the secrets module, not random, for tokens and passwords.",
        "(important) Do not use assert for input validation or security checks; asserts are removed when Python runs with -O.",
        "(important) Do not use bare `except:` or `except Exception: pass`; catch specific exceptions and log or re-raise.",
        "(important) Do not use mutable default arguments (def f(x=[])).",
        "(important) Open files, sockets and connections with `with` so they are always closed.",
        "(important) Set a timeout on network calls (requests, httpx, urllib).",
        "(important) Use the logging module instead of print() in library and service code.",
        "(suggestion) Add type hints to new public functions.",
    ]),
    "go": ("Go", [
        "(critical) Never build SQL with fmt.Sprintf or + on input values; use query placeholders.",
        "(important) Check every returned error; do not assign it to _ unless ignoring it is clearly safe.",
        "(important) Wrap errors with context using fmt.Errorf(\"...: %w\", err) instead of losing the cause.",
        "(important) Close resources with defer right after checking the error (rows.Close(), resp.Body.Close(), file.Close()).",
        "(important) Every goroutine needs a way to stop (context cancellation or a closed channel); avoid goroutine leaks.",
        "(important) Protect maps and shared variables accessed from several goroutines with a mutex or channels.",
        "(important) Pass context.Context as the first argument to functions that do I/O, and respect its cancellation.",
        "(important) Set timeouts on http.Server (ReadHeaderTimeout, ReadTimeout, WriteTimeout) and on http.Client; the defaults never time out.",
        "(critical) Use crypto/rand, not math/rand, for tokens and keys.",
        "(suggestion) Do not panic in library code; return an error.",
    ]),
    "rust": ("Rust", [
        "(important) Do not use unwrap() or expect() on values that can fail at runtime in library or service code; return or handle the error.",
        "(important) Every unsafe block needs a // SAFETY: comment explaining why it is sound.",
        "(important) Do not block the async runtime with blocking I/O or long computation; use spawn_blocking.",
        "(important) Never build SQL with format!; use query parameters.",
        "(suggestion) Avoid needless clone() calls; borrow where possible.",
    ]),
    "cpp": ("C and C++", [
        "(critical) Check buffer sizes; do not use strcpy, strcat, sprintf or gets; use bounded functions or std::string.",
        "(critical) Do not use memory after free, return pointers or references to locals, or read uninitialized variables.",
        "(important) Manage memory and resources with RAII (smart pointers, containers); avoid raw new/delete.",
        "(important) Watch for integer overflow and signed/unsigned mismatches in sizes and indexes.",
        "(important) Protect data shared between threads with a mutex or atomics.",
        "(suggestion) Mark functions and parameters const where they do not modify state.",
    ]),
    "swift": ("Swift", [
        "(important) Do not force-unwrap (!) or force-try (try!) values that can fail; use if let, guard let or do/catch.",
        "(important) Capture self weakly ([weak self]) in escaping closures that could create retain cycles.",
        "(important) Update the UI only on the main thread or @MainActor.",
        "(important) Store secrets in the Keychain, not in UserDefaults or plain files.",
        "(suggestion) Prefer value types (struct) for plain data.",
    ]),
    "php": ("PHP", [
        "(critical) Never build SQL from request input; use PDO or ORM prepared statements with bound parameters.",
        "(critical) Escape output in HTML with htmlspecialchars or the template engine's escaping.",
        "(critical) Do not pass input to eval, include/require, unserialize, system, exec or shell_exec.",
        "(important) Hash passwords with password_hash and check them with password_verify.",
        "(critical) Check the type and size of uploaded files, give them generated names, and store them outside the web root.",
        "(important) Protect state-changing forms against CSRF.",
        "(important) Use strict comparison (===) and declare(strict_types=1) in new files.",
    ]),
    "ruby": ("Ruby", [
        "(critical) Never interpolate input into SQL strings or where(\"...#{x}\"); use placeholders or hash conditions.",
        "(critical) Do not pass input to eval, send, constantize, system or backticks.",
        "(important) Do not use html_safe or raw on content that is not trusted.",
        "(important) Rescue specific exceptions, not Exception, and do not rescue silently.",
        "(suggestion) Freeze string constants and avoid monkey-patching core classes.",
    ]),
    "perl": ("Perl", [
        "(important) Start files with `use strict; use warnings;`.",
        "(critical) Use DBI placeholders (?) instead of interpolating values into SQL.",
        "(critical) Use the three-argument form of open, and the list form of system/exec, so input cannot run shell commands.",
        "(important) Check the result of open, close and system calls, and report $! on failure.",
        "(important) Turn on taint mode (-T) for scripts that handle outside input.",
        "(suggestion) Use lexical (my) variables and filehandles instead of globals and barewords.",
    ]),
    "r": ("R", [
        "(critical) Do not build SQL with paste(); use DBI parameterized queries (dbBind or glue_sql).",
        "(important) Do not use setwd() or absolute paths in shared scripts; use project-relative paths.",
        "(important) Use TRUE and FALSE, not T and F.",
        "(important) Do not grow vectors or data frames inside loops; preallocate or use vectorized functions.",
        "(important) Set a random seed where results must be reproducible, and do not hard-code credentials in scripts.",
        "(suggestion) Prefer seq_along(x) over 1:length(x), which breaks on empty vectors.",
    ]),
    "elixir": ("Elixir and Erlang", [
        "(critical) Do not build Ecto or SQL queries from strings; use Ecto query syntax with pinned (^) values or parameters.",
        "(critical) Do not convert outside input to atoms with String.to_atom or list_to_atom; atoms are never freed. Use to_existing_atom.",
        "(important) Supervise long-running processes; do not start unsupervised processes with spawn for important work.",
        "(important) Do not put large or unbounded data in a single GenServer's state or mailbox; avoid making one process a bottleneck.",
        "(important) Handle {:error, _} results explicitly with case or with; do not pattern match only on {:ok, _} where errors are expected.",
        "(suggestion) Let processes crash for unexpected errors instead of rescuing everything.",
    ]),
    "haskell": ("Haskell", [
        "(important) Do not use partial functions (head, tail, fromJust, !!, read) on values that can fail; use total versions or pattern matching.",
        "(important) Use strict folds (foldl') and strict fields where laziness would build up large thunks.",
        "(important) Do not use unsafePerformIO except with a comment proving it is safe.",
        "(important) Turn on -Wall and handle incomplete pattern matches.",
        "(suggestion) Use newtypes to keep values with the same representation apart (IDs, money, units).",
    ]),
    "lua": ("Lua", [
        "(important) Declare variables with `local`; do not create globals by accident.",
        "(critical) Do not run input with load, loadstring or dofile.",
        "(important) Remember arrays start at 1, and that # is unreliable on tables with holes.",
        "(important) Check the results of pcall and of functions that return nil, err.",
        "(suggestion) Cache frequently used globals and table lookups in locals inside hot loops.",
    ]),
    "cobol": ("COBOL", [
        "(important) Check FILE STATUS after every OPEN, READ, WRITE, REWRITE and CLOSE.",
        "(important) Check SQLCODE or SQLSTATE after every embedded SQL statement.",
        "(important) Make sure numeric fields (PIC) are large enough for the values written to them, and use ON SIZE ERROR on arithmetic that can overflow.",
        "(important) Initialize working storage before use and do not reuse fields for unrelated data.",
        "(important) Do not use GO TO for normal control flow; use PERFORM with clear paragraph or section structure.",
        "(suggestion) Keep copybook changes backward compatible, since many programs may include them.",
    ]),
    "vba": ("VBA", [
        "(important) Start every module with Option Explicit.",
        "(important) Do not use On Error Resume Next for whole procedures; handle errors and reset with On Error GoTo 0.",
        "(critical) Do not build SQL by joining strings; use ADO Command parameters.",
        "(critical) Do not store passwords or connection strings with credentials in the code.",
        "(important) Do not rely on Select/Activate; refer to workbooks, sheets and ranges directly.",
        "(suggestion) Release objects (Set x = Nothing) and turn screen updating back on in error paths.",
    ]),
    "apex": ("Salesforce Apex", [
        "(critical) Do not build dynamic SOQL or SOSL from input; use bind variables (:var), or String.escapeSingleQuotes at the very least.",
        "(critical) Classes must declare `with sharing` (or inherited sharing) unless running without sharing is required and explained; enforce field and object access (WITH USER_MODE, Security.stripInaccessible).",
        "(important) Do not run SOQL queries or DML statements inside loops; bulkify code to handle 200 records at once.",
        "(important) Triggers must handle bulk records and should delegate to a handler class; one trigger per object.",
        "(important) Do not hard-code record IDs or URLs.",
        "(suggestion) Tests must assert results and create their own data; do not use SeeAllData=true.",
    ]),
    "solidity": ("Solidity smart contracts", [
        "(critical) Follow checks-effects-interactions and use a reentrancy guard around external calls that send value.",
        "(critical) Every state-changing function that should be restricted needs access control (onlyOwner or roles).",
        "(critical) Do not use tx.origin for authorization.",
        "(critical) Check the return value of low-level call, send and delegatecall, and never delegatecall to untrusted addresses.",
        "(important) Do not use block.timestamp or blockhash as a source of randomness.",
        "(important) Avoid loops over arrays that can grow without limit (gas limits), and pin the compiler version.",
    ]),
    "javascript": ("JavaScript", [
        "(critical) Do not pass untrusted input to eval, new Function, setTimeout with a string, or innerHTML/outerHTML/document.write.",
        "(critical) Do not put secrets, API keys or tokens in front-end code; anything shipped to the browser is public.",
        "(important) Use === and !== instead of == and !=.",
        "(important) Every promise must be awaited or have a .catch(); do not leave unhandled rejections.",
        "(important) Use const or let, never var.",
        "(important) Do not mutate function arguments or shared objects unexpectedly; copy them first.",
        "(important) Remove console.log and debugger statements from production code; use the project's logger.",
        "(suggestion) Use optional chaining (?.) and nullish coalescing (??) instead of long && chains or || defaults that break on 0 or ''.",
    ]),
    "typescript": ("TypeScript", [
        "(important) Do not use `any`; use a precise type, a generic, or `unknown` with a type guard.",
        "(important) Do not silence the compiler with @ts-ignore, @ts-nocheck or unnecessary `as` casts; fix the type instead.",
        "(important) Avoid the non-null assertion (!) on values that can really be null or undefined.",
        "(important) Validate data from outside the program (API responses, request bodies, JSON.parse) before trusting its type.",
        "(suggestion) Give exported functions explicit parameter and return types.",
        "(suggestion) Prefer union types of string literals over plain string for fixed sets of values.",
    ]),
    # --------------------------------------------------------------- frameworks
    "nodejs": ("Node.js back ends (Express, NestJS, Fastify, Koa)", [
        "(critical) Never build SQL or NoSQL queries from request input; use parameterized queries or the ORM's query builder.",
        "(critical) Do not pass request input to child_process.exec, or to fs paths without checking it stays inside an allowed folder (path traversal).",
        "(critical) Routes that change or return protected data must check authentication and authorization.",
        "(critical) Do not merge or deep-copy request objects into other objects without blocking __proto__, constructor and prototype keys (prototype pollution).",
        "(critical) Do not turn off TLS verification (rejectUnauthorized: false, NODE_TLS_REJECT_UNAUTHORIZED=0).",
        "(important) Do not run regular expressions with nested quantifiers on request input (ReDoS); limit input length or use a safe pattern.",
        "(important) Do not use synchronous fs, crypto or zlib calls (readFileSync and similar) in request handlers.",
        "(important) Every async route handler must catch errors and pass them to the error middleware; do not crash the process.",
        "(important) Validate request body, query and params against a schema before use.",
        "(important) Do not send stack traces or internal error details to clients.",
        "(important) Read configuration and secrets from environment variables, not from code.",
        "(suggestion) Set security headers (for example with helmet) and a request body size limit.",
    ]),
    "react": ("React", [
        "(critical) Do not use dangerouslySetInnerHTML with data that is not sanitized.",
        "(important) Call hooks only at the top level of components and custom hooks, never inside conditions or loops.",
        "(important) useEffect, useMemo and useCallback dependency arrays must list every value they use.",
        "(important) Effects that subscribe, set timers or start requests must clean up (return a cleanup function or abort the request).",
        "(important) List items need a stable, unique key; do not use the array index when the list can change order.",
        "(important) Do not mutate state or props directly; create new objects and arrays.",
        "(suggestion) Do not copy props into state unless the component really needs its own copy.",
        "(suggestion) Split components that do several unrelated jobs, and keep data fetching out of presentational components.",
    ]),
    "nextjs": ("Next.js", [
        "(critical) Do not expose secrets through NEXT_PUBLIC_ variables or by passing them as props to client components.",
        "(critical) Server actions and API route handlers must check authentication and authorization themselves, and validate their input.",
        "(important) Keep 'use client' to the components that need it; do not mark whole pages as client components without reason.",
        "(important) Do not import server-only code (database clients, secrets) into client components; use the server-only package where helpful.",
        "(important) Set caching and revalidation deliberately for fetches and routes that return user-specific data.",
        "(suggestion) Use next/image and next/link instead of plain img and a tags.",
    ]),
    "angular": ("Angular", [
        "(critical) Do not bypass sanitization with bypassSecurityTrustHtml/Url/Script on data that is not trusted.",
        "(important) Unsubscribe from observables (async pipe, takeUntil, takeUntilDestroyed) to avoid memory leaks.",
        "(important) Do not nest subscribe() calls; compose with switchMap, mergeMap or combineLatest.",
        "(important) Keep HTTP calls and business logic in services, not in components.",
        "(important) Do not call functions or heavy getters in templates; use pipes or precomputed values.",
        "(important) Use trackBy (or track in @for) for lists that change.",
        "(suggestion) Prefer OnPush change detection for presentational components.",
        "(suggestion) Use typed reactive forms instead of untyped FormGroup.",
    ]),
    "vue": ("Vue", [
        "(critical) Do not use v-html with data that is not sanitized.",
        "(important) Do not mutate props; emit an event or use a local copy.",
        "(important) Every v-for needs a stable, unique :key.",
        "(important) Do not use v-if and v-for on the same element.",
        "(important) Clean up listeners, timers and subscriptions in onUnmounted/beforeUnmount.",
        "(suggestion) Use computed properties instead of methods for derived values used in templates.",
    ]),
    "svelte": ("Svelte", [
        "(critical) Do not use {@html} with data that is not sanitized.",
        "(important) Unsubscribe from manual store subscriptions and clean up in onDestroy (or the $effect cleanup).",
        "(important) Every keyed {#each} block over a changing list needs a key: {#each items as item (item.id)}.",
        "(important) Do not put secrets in code that runs in the browser; in SvelteKit keep them in $env/static/private or server files.",
        "(suggestion) Keep reactive statements and effects small and free of unrelated side effects.",
    ]),
    "jquery": ("jQuery", [
        "(critical) Do not pass untrusted data to .html(), .append(), .prepend() or $(string); use .text() or build elements safely.",
        "(important) Use event delegation (.on with a selector) for elements added later, and remove handlers you no longer need.",
        "(important) Cache selectors used more than once instead of querying the DOM again.",
        "(important) Handle failures of $.ajax calls (.fail or error callbacks).",
        "(suggestion) Do not add jQuery to code that only needs a few lines of plain DOM APIs.",
    ]),
    "spring": ("Spring and Spring Boot", [
        "(critical) Endpoints that change or return protected data must be secured (Spring Security rules or @PreAuthorize); do not permitAll() by accident.",
        "(critical) Do not turn off CSRF protection for browser-facing applications without a clear reason.",
        "(critical) Do not expose all Actuator endpoints publicly; limit them and secure them.",
        "(important) Use constructor injection instead of field injection with @Autowired.",
        "(important) @Transactional (and @Async, @Cacheable) is skipped when a method calls another method of the same class, and never applies to private methods. Put it on service methods called from other beans, with readOnly = true for reads.",
        "(important) Validate request bodies with @Valid and bean validation annotations.",
        "(important) Do not return JPA entities directly from controllers; use DTOs so internal fields and lazy relations are not exposed.",
        "(important) Handle errors in one place with @ControllerAdvice, and do not leak stack traces in responses.",
        "(suggestion) Keep secrets out of application.properties/yml in git; use environment variables or a secrets store.",
    ]),
    "django": ("Django", [
        "(critical) Do not use raw(), extra() or cursor.execute() with string formatting of input; pass params.",
        "(critical) Do not mark user content safe with mark_safe or |safe.",
        "(critical) DEBUG must be False in production, and SECRET_KEY must come from the environment.",
        "(critical) Views that change or return protected data need login_required, permission checks or object-level checks.",
        "(important) Do not disable CSRF protection with csrf_exempt without a clear reason.",
        "(important) Avoid N+1 queries; use select_related and prefetch_related.",
        "(important) Every model change needs a migration, and migrations must not be edited after they have run.",
        "(suggestion) Keep business logic out of views; use model methods or services.",
    ]),
    "flask": ("Flask", [
        "(critical) Never run with debug=True in production; the debugger allows code execution.",
        "(critical) Do not render user input with render_template_string or the |safe filter.",
        "(critical) SECRET_KEY must come from the environment, not from code.",
        "(important) Protect state-changing forms against CSRF (for example Flask-WTF).",
        "(important) Validate request.json, request.args and request.form before use.",
        "(suggestion) Use blueprints and an application factory for larger apps.",
    ]),
    "fastapi": ("FastAPI", [
        "(critical) Endpoints that change or return protected data need an authentication dependency and authorization checks.",
        "(important) Do not call blocking code (requests, time.sleep, sync database drivers) inside async def endpoints; use def or an async client.",
        "(important) Use Pydantic models for request bodies and response_model, so extra internal fields are not returned.",
        "(important) Close database sessions with a dependency that uses yield.",
        "(important) Restrict CORS origins; do not allow * with credentials.",
        "(suggestion) Return proper HTTP status codes with HTTPException instead of 200 with an error body.",
    ]),
    "android": ("Android", [
        "(critical) Do not store tokens, passwords or keys in SharedPreferences, plain files or code; use the Android Keystore or EncryptedSharedPreferences.",
        "(critical) Do not export activities, services, receivers or providers (android:exported=\"true\") unless other apps must use them, and protect them with permissions.",
        "(critical) Do not allow cleartext HTTP traffic or trust all certificates.",
        "(important) Do not do network or disk work on the main thread; use coroutines, WorkManager or background executors.",
        "(important) Do not keep references to Activity or View in long-lived objects (memory leaks); use lifecycle-aware components.",
        "(important) Validate data from Intents and deep links before using it.",
        "(suggestion) Do not log personal data or tokens with Log.d/Log.i.",
    ]),
    "rails": ("Ruby on Rails", [
        "(critical) Use strong parameters; never pass params straight to create or update.",
        "(critical) Do not interpolate params into where, order, pluck or find_by_sql.",
        "(important) Avoid N+1 queries; use includes or preload.",
        "(important) Do not skip CSRF protection (skip_forgery_protection) for browser-facing controllers.",
        "(important) Migrations must be reversible (or define down), and must not edit migrations that have run.",
        "(important) Add database indexes and constraints for new foreign keys and unique validations.",
        "(suggestion) Keep controllers thin; move business logic to models or service objects.",
    ]),
    # ----------------------------------------------------------------- web, APIs
    "html": ("HTML and templates", [
        "(critical) Do not put secrets or internal URLs in HTML, comments or inline scripts.",
        "(important) Links with target=\"_blank\" to other sites need rel=\"noopener noreferrer\".",
        "(important) Images need alt text, form inputs need labels, and buttons must be real <button> elements, so the page works with screen readers and keyboards.",
        "(important) Load scripts and styles from trusted sources over HTTPS, with integrity attributes for CDN files.",
        "(important) Avoid inline event handlers (onclick=\"...\") and inline scripts; they block a strict Content Security Policy.",
        "(suggestion) Use semantic elements (header, nav, main, section) and one h1 per page.",
    ]),
    "css": ("CSS, SCSS and Less", [
        "(important) Do not use !important except to override third-party styles.",
        "(important) Keep enough color contrast for text (WCAG AA), and do not remove focus outlines without a visible replacement.",
        "(important) Avoid very deep selector nesting and IDs in selectors; they make styles hard to override.",
        "(suggestion) Use variables or design tokens for colors, spacing and fonts instead of repeated literal values.",
        "(suggestion) Use relative units (rem, %) for font sizes and layout so pages scale.",
    ]),
    "graphql": ("GraphQL", [
        "(critical) Resolvers must check authorization for every field and object they return, not only at the top-level query.",
        "(important) Limit query depth and complexity, and paginate list fields, to stop very expensive queries.",
        "(important) Batch database access in resolvers (DataLoader or similar) to avoid N+1 queries.",
        "(important) Do not make breaking schema changes (removing or renaming fields, making nullable fields non-null in inputs); deprecate first.",
        "(important) Turn off introspection and detailed errors in production unless the API is public.",
        "(suggestion) Use input types for mutations and give fields descriptions.",
    ]),
    "openapi": ("OpenAPI and Swagger", [
        "(important) Every operation needs a security requirement unless it is meant to be public.",
        "(important) Do not make breaking changes to an existing API version (removing fields or endpoints, adding required fields, changing types); add a new version.",
        "(important) Document error responses (4xx/5xx) and request validation rules (required, formats, min/max).",
        "(suggestion) Give every operation a unique operationId, a summary and examples.",
    ]),
    "protobuf": ("Protocol Buffers and gRPC", [
        "(critical) Never change the number or type of an existing field, or reuse a deleted field's number; mark removed fields as reserved.",
        "(important) Do not rename or remove messages, fields, services or methods that clients use; deprecate them first.",
        "(important) gRPC calls must set deadlines, and servers must check authentication on each method.",
        "(suggestion) Follow naming conventions: CamelCase messages, snake_case fields, an UNSPECIFIED = 0 value first in enums.",
    ]),
    # ---------------------------------------------------------------- databases
    "sql": ("SQL (all databases)", [
        "(critical) Dynamic SQL in procedures must use parameters, never concatenated input.",
        "(critical) UPDATE and DELETE statements must have a WHERE clause unless changing every row is clearly intended.",
        "(important) Do not use SELECT * in application queries or views; list the columns.",
        "(important) Filter and join on indexed columns; do not wrap indexed columns in functions in WHERE clauses.",
        "(important) New foreign key columns and columns used in frequent filters need an index.",
        "(important) Keep transactions short and handle errors with rollback; avoid row-by-row cursors where a set-based statement works.",
        "(important) Compare with NULL using IS NULL / IS NOT NULL, not = NULL.",
        "(suggestion) Give tables, columns and constraints clear, consistent names.",
    ]),
    "sqlserver": ("SQL Server (T-SQL)", [
        "(critical) Run dynamic SQL with sp_executesql and parameters, never EXEC(@sql) with concatenated input.",
        "(important) Do not use WITH (NOLOCK) or READ UNCOMMITTED on data where correct results matter; it can return missing or duplicate rows.",
        "(important) Use SCOPE_IDENTITY() or OUTPUT, not @@IDENTITY, to get a new identity value.",
        "(important) Use TRY...CATCH with XACT_ABORT ON and roll back open transactions in the CATCH block.",
        "(important) Add SET NOCOUNT ON to stored procedures.",
        "(important) Match parameter and column types (NVARCHAR vs VARCHAR) to avoid implicit conversions that skip indexes.",
        "(suggestion) Schema-qualify object names (dbo.Table).",
    ]),
    "oracle": ("Oracle (PL/SQL)", [
        "(critical) Use bind variables in EXECUTE IMMEDIATE and DBMS_SQL; never concatenate input.",
        "(important) Do not COMMIT inside loops or in procedures that callers expect to be part of their transaction.",
        "(important) Do not swallow errors with WHEN OTHERS THEN NULL; log and re-raise.",
        "(important) Use BULK COLLECT with LIMIT and FORALL instead of row-by-row processing of large sets.",
        "(important) Remember that '' is NULL in Oracle; check conditions that compare with empty strings.",
        "(important) Use AUTONOMOUS_TRANSACTION only for logging, never for business data.",
        "(suggestion) Put related procedures in packages and declare variables with %TYPE and %ROWTYPE.",
    ]),
    "postgres": ("PostgreSQL", [
        "(critical) Use format() with %I and %L (or USING parameters) for dynamic SQL in PL/pgSQL; never concatenate input.",
        "(important) Create indexes on large tables with CREATE INDEX CONCURRENTLY, outside a transaction.",
        "(important) Adding a column with a volatile default, changing a column type or adding a NOT NULL constraint can rewrite or lock big tables; plan them in steps.",
        "(important) Use timestamptz instead of timestamp for points in time.",
        "(important) Use bigint or identity columns for keys of tables that can grow large.",
        "(suggestion) Prefer jsonb over json, and add GIN indexes for queried jsonb fields.",
    ]),
    "mysql": ("MySQL and MariaDB", [
        "(critical) Use prepared statements (PREPARE ... USING) for dynamic SQL; never concatenate input.",
        "(important) Use utf8mb4, not utf8, for text columns and tables.",
        "(important) Use InnoDB tables, not MyISAM.",
        "(important) Large ALTER TABLE statements can lock tables; use online DDL options (ALGORITHM=INPLACE, LOCK=NONE) or an online schema change tool.",
        "(important) Do not rely on implicit type conversion or on GROUP BY without ONLY_FULL_GROUP_BY.",
        "(suggestion) Use DATETIME or TIMESTAMP consistently and store times in UTC.",
    ]),
    "sqlite": ("SQLite", [
        "(critical) Use ? or named parameters; never format input into SQL strings.",
        "(important) Turn on foreign key enforcement (PRAGMA foreign_keys = ON) for each connection.",
        "(important) Wrap many writes in one transaction; use WAL mode and a busy timeout when several processes write.",
        "(important) SQLite has loose typing; add CHECK constraints or STRICT tables where types matter.",
        "(suggestion) Close cursors and connections, and do not share one connection across threads without care.",
    ]),
    "mongodb": ("MongoDB", [
        "(critical) Do not pass request objects straight into queries; check that values are the expected type so operators like $ne or $where cannot be injected. Never use $where or mapReduce with input.",
        "(important) Queries on large collections need a matching index; avoid unindexed queries and regex queries that do not start with ^.",
        "(important) Use projections to return only needed fields, and paginate with a range on an indexed field rather than large skip() values.",
        "(important) Use multi-document transactions or careful update operators ($set, $inc) instead of read-modify-write, so concurrent updates are not lost.",
        "(important) Validate documents with schema validation or the ODM schema; set write concern for important data.",
        "(suggestion) Do not let arrays inside documents grow without limit.",
    ]),
    "redis": ("Redis", [
        "(important) Do not use KEYS * or other O(N) commands on production data; use SCAN.",
        "(important) Set an expiry (TTL) on cache keys, and plan what happens when the cache is empty or down.",
        "(important) Use MULTI/EXEC, Lua scripts or SET NX with expiry for atomic operations and locks; read-then-write is not safe.",
        "(critical) Require authentication and TLS for Redis connections; do not hard-code passwords.",
        "(suggestion) Namespace keys (app:entity:id) and keep values small.",
    ]),
    "cassandra": ("Cassandra and ScyllaDB", [
        "(critical) Use prepared statements with bound values; never build CQL from input.",
        "(important) Design tables around queries; do not use ALLOW FILTERING or secondary indexes on large tables.",
        "(important) Keep partitions bounded in size; avoid partition keys that grow without limit.",
        "(important) Avoid large batches across partitions, and choose consistency levels deliberately.",
        "(suggestion) Use TTLs for data that expires instead of mass deletes, which create tombstones.",
    ]),
    "dynamodb": ("DynamoDB", [
        "(important) Use Query with a key condition, not Scan, for regular reads.",
        "(important) Choose partition keys that spread traffic evenly; avoid hot keys.",
        "(important) Use condition expressions or transactions for updates that must not overwrite concurrent changes.",
        "(important) Handle pagination (LastEvaluatedKey) and unprocessed items in batch calls.",
        "(suggestion) Use TTL for data that expires, and project only needed attributes.",
    ]),
    "db2": ("IBM Db2", [
        "(critical) Use parameter markers (?) for dynamic SQL; never concatenate input.",
        "(important) Do not use WITH UR (uncommitted read) where correct results matter.",
        "(important) Commit large batch updates in chunks to avoid lock escalation and full transaction logs.",
        "(important) Check SQLCODE/SQLSTATE in embedded SQL and stored procedures, and handle +100 (no rows) deliberately.",
        "(suggestion) Run RUNSTATS after large data changes so the optimizer has current statistics.",
    ]),
    "snowflake": ("Snowflake", [
        "(critical) Use bind variables in stored procedures and connectors; never build SQL from input.",
        "(critical) Grant roles with least privilege; do not use ACCOUNTADMIN or SYSADMIN for application access.",
        "(important) Avoid SELECT * on large tables and filter on clustering keys so queries prune partitions.",
        "(important) Size warehouses deliberately and set auto-suspend, so queries do not run up cost.",
        "(important) Make loads idempotent (COPY INTO with load history, or MERGE) so reruns do not duplicate rows.",
    ]),
    "bigquery": ("Google BigQuery", [
        "(critical) Use query parameters (@name) in client code; never format input into SQL.",
        "(important) Filter on the partition column and select only needed columns; BigQuery charges by data scanned.",
        "(important) Partition and cluster large tables, and set require_partition_filter where useful.",
        "(important) Use MERGE or idempotent writes so reruns do not duplicate data.",
        "(suggestion) Set a maximum bytes billed limit for ad hoc and scheduled queries.",
    ]),
    "elasticsearch": ("Elasticsearch and OpenSearch", [
        "(critical) Do not pass user input into query_string or script queries without escaping; use match or term queries with parameters.",
        "(important) Define explicit mappings for new indexes instead of relying on dynamic mapping.",
        "(important) Use search_after or point-in-time for deep pagination, not large from + size values.",
        "(important) Use the bulk API for many writes, and handle partial failures in its response.",
        "(critical) Require authentication and TLS on cluster connections.",
    ]),
    # ---------------------------------------------------------- migrations, ORMs
    "flyway": ("Flyway migrations", [
        "(critical) Never edit, rename or delete a migration that may already have run; add a new migration instead.",
        "(critical) Migration versions must be unique and newer than every existing version in the same location.",
        "(important) File names must follow V<version>__<description>.sql (two underscores), or R__<description>.sql for repeatable migrations.",
        "(critical) Do not drop a table or column that currently deployed code still uses; remove it in a later release.",
        "(important) Make schema changes safe to re-run where the database allows it (IF EXISTS / IF NOT EXISTS, guarded inserts).",
        "(important) Keep one logical change per migration; do not mix schema changes with large data updates.",
        "(important) Call out long locks: index builds or data updates on large tables need a note on lock impact or batching.",
    ]),
    "liquibase": ("Liquibase changelogs", [
        "(critical) Never edit a changeSet that may already have run (it changes the checksum); add a new changeSet instead.",
        "(important) Every changeSet needs a unique id and author, and one logical change.",
        "(important) Add preconditions (tableExists, columnExists) where a change might already be applied, with a sensible onFail.",
        "(important) Provide rollback for changes Liquibase cannot roll back automatically (raw SQL, data changes).",
        "(critical) Do not drop tables or columns that deployed code still uses; remove them in a later release.",
        "(suggestion) Use contexts or labels for environment-specific data instead of separate changelogs.",
    ]),
    "hibernate": ("Hibernate and JPA", [
        "(critical) Do not build JPQL or HQL with string concatenation; use named or positional parameters, or the Criteria API.",
        "(important) Use FetchType.LAZY for to-many relations (and usually to-one), and fetch what you need with JOIN FETCH or entity graphs to avoid N+1 queries.",
        "(important) Do not access lazy relations outside a transaction (LazyInitializationException), and do not turn on open-session-in-view to hide it.",
        "(important) Implement equals/hashCode on entities using a stable business key or ID-safe logic, not all fields.",
        "(important) Use @Version for optimistic locking on entities edited concurrently.",
        "(suggestion) Use pagination for large result sets and read-only queries for reporting.",
    ]),
    "entityframework": ("Entity Framework Core and EF migrations", [
        "(critical) Use FromSqlInterpolated or parameters with FromSqlRaw/ExecuteSqlRaw; never concatenate input.",
        "(important) Use AsNoTracking for read-only queries and project with Select to load only needed columns.",
        "(important) Avoid N+1 queries; use Include or projections, and do not call the database inside loops.",
        "(important) Keep DbContext scoped per request; do not share one instance across threads.",
        "(critical) Do not edit migrations that have already been applied; generated migrations that drop columns or tables need review for data loss.",
        "(suggestion) Use async methods (ToListAsync, SaveChangesAsync) in web applications.",
    ]),
    "sqlalchemy": ("SQLAlchemy and Alembic", [
        "(critical) Use bound parameters (text() with :name params) instead of formatting input into SQL.",
        "(important) Use session context managers and close sessions; do not share a session between threads.",
        "(important) Avoid N+1 queries with selectinload or joinedload.",
        "(critical) Never edit an Alembic revision that has run; autogenerated migrations must be reviewed for drops and renames before merging.",
        "(important) Alembic revisions need a working downgrade() unless that is clearly impossible.",
    ]),
    "sequelize": ("Sequelize", [
        "(critical) Use replacements or bind parameters with sequelize.query; never interpolate input into raw SQL, and do not pass request objects straight into where.",
        "(important) Use transactions for multi-step writes and pass the transaction to every call.",
        "(important) Avoid N+1 queries; use include, and limit attributes to the columns you need.",
        "(important) Do not use sync({ force: true }) or sync({ alter: true }) outside local development; use migrations.",
    ]),
    "typeorm": ("TypeORM", [
        "(critical) Use parameters (:name with setParameters) in QueryBuilder and query(); never interpolate input.",
        "(important) Do not use synchronize: true outside local development; use migrations.",
        "(important) Use transactions (QueryRunner or manager.transaction) for multi-step writes.",
        "(important) Load relations deliberately (relations or joins) to avoid N+1 queries and over-fetching.",
    ]),
    "prisma": ("Prisma", [
        "(critical) Use $queryRaw with tagged templates (which are parameterized), not $queryRawUnsafe with input.",
        "(important) Use select or include to load only what is needed, and avoid queries inside loops.",
        "(important) Use $transaction for multi-step writes.",
        "(critical) Review generated migrations for dropped columns or tables before merging, and never edit applied migrations.",
        "(suggestion) Reuse one PrismaClient instance instead of creating one per request.",
    ]),
    "knex": ("Knex", [
        "(critical) Use ? bindings with knex.raw; never interpolate input into raw SQL.",
        "(important) Every migration needs a working down function.",
        "(important) Use transactions (knex.transaction) for multi-step writes.",
        "(critical) Never edit a migration that has run; add a new one.",
    ]),
    "mybatis": ("MyBatis and iBATIS", [
        "(critical) Use #{param} for values in mapper SQL; ${param} pastes text into the SQL and allows injection. Use ${} only for values checked against a fixed list (for example sort columns).",
        "(important) Build dynamic SQL with <if>, <where>, <set> and <foreach>, and make sure an empty list in <foreach> does not produce invalid SQL or match every row.",
        "(important) Avoid N+1 selects from nested <association>/<collection> selects; use joined result maps or batch loading.",
        "(important) Keep mapper XML and mapper interfaces in sync (ids, parameter names, result types).",
        "(suggestion) Use resultMap for non-trivial mappings instead of relying on automatic column mapping.",
    ]),
    # ---------------------------------------------------------- data, messaging
    "kafka": ("Kafka and message queues", [
        "(important) Consumers must be idempotent; messages can be delivered more than once.",
        "(important) Commit offsets only after a message is fully processed, and send failing messages to a retry or dead-letter topic instead of blocking or dropping them.",
        "(important) Producers of important data need acks=all and idempotence enabled.",
        "(important) Choose message keys so related messages keep their order and load spreads across partitions.",
        "(important) Keep message schemas backward compatible (schema registry or versioned payloads).",
        "(critical) Use TLS and authentication for broker connections, and do not put secrets or personal data in message keys or headers.",
    ]),
    "spark": ("Apache Spark and PySpark", [
        "(important) Do not collect() or toPandas() large datasets to the driver.",
        "(important) Prefer built-in functions over Python UDFs, which are much slower.",
        "(important) Avoid unnecessary shuffles; broadcast small tables in joins and watch for skewed keys.",
        "(important) Cache only data that is reused, and unpersist it when done.",
        "(important) Write outputs idempotently (overwrite partitions or MERGE) so reruns do not duplicate data.",
        "(critical) Do not build SQL strings from input for spark.sql; use DataFrame APIs or parameters.",
    ]),
    "airflow": ("Apache Airflow", [
        "(important) Tasks must be idempotent and safe to retry; use the run's logical date, not datetime.now().",
        "(important) Do not do heavy work or database calls at the top level of DAG files; it runs on every scheduler parse.",
        "(critical) Keep credentials in Airflow connections or a secrets backend, not in DAG code or Variables in plain text.",
        "(important) Set retries, timeouts (execution_timeout) and catchup deliberately.",
        "(suggestion) Pass small values through XCom only; store large data in external storage.",
    ]),
    "dbt": ("dbt", [
        "(important) Refer to models with ref() and to raw tables with source(), never by hard-coded table names.",
        "(important) Add tests (unique, not_null, relationships) for primary keys and important columns.",
        "(important) Incremental models need a correct unique_key and filter, so reruns do not duplicate or miss rows.",
        "(suggestion) Document models and columns in schema.yml, and keep one model per business concept.",
    ]),
    # ----------------------------------------------------------- build, scripts
    "dependencies": ("Dependency files (Maven, npm, pip, NuGet, Go, Cargo, Composer, Bundler)", [
        "(important) Pin dependency versions (or commit the lock file); do not use ranges like *, latest, LATEST or 1.+ in shared builds.",
        "(important) Do not add dependencies with known vulnerabilities, or very old or unmaintained versions; mention any upgrade that is a major version jump.",
        "(important) Update the lock file together with the manifest.",
        "(important) Do not add a new dependency for something the platform or an existing dependency already does.",
        "(important) Check that the licence of a new dependency fits the project.",
        "(critical) Do not put repository credentials or tokens in dependency files; use the build tool's credential settings.",
        "(suggestion) Keep test and build tools in dev or test scope, not in the runtime dependencies.",
    ]),
    "tests": ("Test code (JUnit, NUnit, xUnit, pytest, Jest, Mocha, Go test and others)", [
        "(important) Every test must assert something meaningful; a test that only runs code without checking results proves little.",
        "(important) Tests must not depend on each other, on run order, on the current time, or on real external services; use fakes, mocks or fixed clocks.",
        "(important) Do not use sleeps to wait for async work; wait on a condition or use the framework's async support.",
        "(important) Cover the new behavior and its edge cases (empty input, nulls, errors), not only the happy path.",
        "(important) Do not commit skipped or disabled tests (@Ignore, @Disabled, it.skip, xit, pytest.mark.skip) without a reason and a ticket.",
        "(suggestion) Name tests after the behavior they check, and keep each test focused on one thing.",
    ]),
    "gradle": ("Gradle builds", [
        "(important) Pin dependency and plugin versions; do not use dynamic versions (1.+, latest.release).",
        "(critical) Do not put repository credentials or tokens in build files; use gradle.properties outside the repo or environment variables.",
        "(important) Use only trusted repositories over HTTPS; do not add mavenLocal() or plain HTTP repositories to shared builds.",
        "(suggestion) Use implementation instead of api or compile unless the dependency is part of the public API.",
    ]),
    "shell": ("Shell scripts (bash, PowerShell)", [
        "(important) Quote variables (\"$var\") to avoid word splitting and globbing.",
        "(important) Start bash scripts with `set -euo pipefail` or check the exit status of important commands.",
        "(critical) Do not eval or execute input, and do not echo secrets to logs.",
        "(important) Create temporary files with mktemp, not fixed names in /tmp.",
        "(suggestion) In PowerShell, use approved verbs and Set-StrictMode -Version Latest.",
    ]),
    # ------------------------------------------------------------ infra, CI/CD
    "docker": ("Docker", [
        "(important) Do not run the container as root; add a USER instruction.",
        "(critical) Do not copy secrets into the image or pass them with ARG/ENV; use build secrets or runtime configuration.",
        "(important) Pin base images to a specific version, not latest.",
        "(important) Use a .dockerignore and multi-stage builds so build tools and source files do not end up in the final image.",
        "(suggestion) Combine package install and cleanup in one RUN step to keep layers small.",
    ]),
    "kubernetes": ("Kubernetes manifests", [
        "(critical) Do not put secrets in ConfigMaps or plain manifests; use Secrets from a secrets manager or sealed/external secrets.",
        "(important) Containers must not run as root or privileged: set runAsNonRoot, allowPrivilegeEscalation: false and drop capabilities.",
        "(important) Set CPU and memory requests and limits.",
        "(important) Add readiness and liveness probes.",
        "(important) Pin image tags (or digests); do not use latest.",
        "(important) Do not use hostPath, hostNetwork or hostPID without a clear reason.",
        "(suggestion) Use a dedicated ServiceAccount with the least RBAC permissions needed.",
    ]),
    "helm": ("Helm charts", [
        "(critical) Do not put real secrets in values.yaml; reference existing Secrets or a secrets manager.",
        "(important) Quote string values in templates (| quote) and use required for values that must be set.",
        "(important) Bump the chart version when the chart changes.",
        "(important) Keep security settings (securityContext, resources, probes) configurable with safe defaults.",
        "(suggestion) Use helpers (_helpers.tpl) for repeated labels and names.",
    ]),
    "ansible": ("Ansible", [
        "(critical) Keep secrets in Ansible Vault or a secrets manager, and use no_log: true on tasks that handle them.",
        "(important) Use modules instead of command or shell where a module exists, so tasks are idempotent.",
        "(important) Tasks using command or shell need changed_when or creates/removes so reruns do not report false changes.",
        "(important) Use become only where needed, not for whole plays by default.",
        "(suggestion) Name every task and use fully qualified collection names (ansible.builtin.copy).",
    ]),
    "terraform": ("Terraform", [
        "(critical) Do not hard-code credentials or secrets; use variables marked sensitive or a secrets manager.",
        "(critical) Do not open security groups or firewall rules to 0.0.0.0/0 except for public load balancer ports.",
        "(important) Turn on encryption at rest and block public access for storage buckets and databases.",
        "(important) Pin provider and module versions.",
        "(suggestion) Tag resources consistently and describe every variable.",
    ]),
    "cloudformation": ("AWS CloudFormation and SAM", [
        "(critical) Do not put secrets in templates or parameter defaults; use Secrets Manager or SSM SecureString references, and NoEcho for secret parameters.",
        "(critical) IAM policies must not use Action: \"*\" or Resource: \"*\" unless clearly needed; grant least privilege.",
        "(critical) Security groups must not allow 0.0.0.0/0 except for public load balancer ports.",
        "(important) Turn on encryption and block public access for S3 buckets, RDS and other data stores.",
        "(important) Set DeletionPolicy/UpdateReplacePolicy to Retain or Snapshot for stateful resources.",
    ]),
    "bicep": ("Azure Bicep and ARM", [
        "(critical) Mark secret parameters with @secure() and do not output secrets.",
        "(critical) Do not allow public network access or 0.0.0.0/0 firewall rules on storage, databases and key vaults unless needed.",
        "(important) Turn on HTTPS only, the latest TLS version and encryption for storage and web apps.",
        "(important) Use managed identities instead of keys and connection strings where possible.",
        "(suggestion) Use modules for repeated resources, and pin API versions deliberately.",
    ]),
    "github-actions": ("GitHub Actions workflows", [
        "(critical) Do not use pull_request_target or workflow_run together with checking out or running code from the pull request; that gives untrusted code access to secrets.",
        "(critical) Do not put ${{ github.event.* }} values (titles, branch names, comments) straight into run scripts; pass them through env variables to avoid script injection.",
        "(important) Set least-privilege permissions at the workflow or job level (for example contents: read).",
        "(important) Pin third-party actions to a full commit SHA, not a branch or moving tag.",
        "(important) Do not print secrets, and do not pass secrets to steps that run untrusted code.",
        "(suggestion) Set timeout-minutes and concurrency groups for long or repeated jobs.",
    ]),
    "gitlab-ci": ("GitLab CI", [
        "(critical) Do not echo secrets; store them as masked and protected CI/CD variables.",
        "(critical) Jobs with deploy credentials must run only on protected branches or tags.",
        "(important) Pin images and included templates to specific versions.",
        "(important) Do not run untrusted merge request code in jobs that have access to protected variables.",
        "(suggestion) Use rules: instead of only/except, and cache dependencies deliberately.",
    ]),
    "azure-pipelines": ("Azure Pipelines", [
        "(critical) Keep secrets in secret variables or Key Vault linked variable groups, and never echo them.",
        "(critical) Do not insert untrusted values (branch names, PR titles) straight into script steps; pass them as environment variables.",
        "(important) Pin task major versions and container images.",
        "(important) Protect deployment environments with approvals and checks.",
        "(suggestion) Use templates for repeated stages and jobs.",
    ]),
    "jenkins": ("Jenkinsfile pipelines", [
        "(critical) Use withCredentials for secrets and single-quoted sh strings so secrets are not interpolated into commands or logs.",
        "(critical) Do not interpolate parameters or branch names straight into sh steps; pass them as environment variables.",
        "(important) Set a timeout for the pipeline and for steps that can hang.",
        "(important) Run builds on agents, not on the controller, and pin tool and image versions.",
        "(suggestion) Prefer declarative pipelines and shared libraries over long scripted blocks.",
    ]),
}

PACKS: dict[str, list[str]] = {name: rules for name, (_, rules) in _PACKS.items()}
DESCRIPTIONS: dict[str, str] = {name: desc for name, (desc, _) in _PACKS.items()}

# ------------------------------------------------------------------ detection

_EXTENSIONS = {
    ".java": ["java"],
    ".kt": ["kotlin"], ".kts": ["kotlin"],
    ".scala": ["scala"], ".sc": ["scala"],
    ".groovy": ["groovy"], ".gvy": ["groovy"],
    ".gradle": ["groovy", "gradle"],
    ".dart": ["dart"],
    ".m": ["objc"], ".mm": ["objc", "cpp"],
    ".cs": ["dotnet"], ".csproj": ["dotnet"], ".cshtml": ["dotnet", "html"], ".razor": ["dotnet", "html"],
    ".vb": ["dotnet", "vbnet"], ".vbproj": ["dotnet", "vbnet"],
    ".fs": ["dotnet", "fsharp"], ".fsx": ["dotnet", "fsharp"], ".fsi": ["dotnet", "fsharp"], ".fsproj": ["dotnet", "fsharp"],
    ".py": ["python"],
    ".go": ["go"],
    ".rs": ["rust"],
    ".c": ["cpp"], ".h": ["cpp"], ".cc": ["cpp"], ".cpp": ["cpp"], ".cxx": ["cpp"], ".hpp": ["cpp"],
    ".swift": ["swift"],
    ".php": ["php"],
    ".rb": ["ruby"], ".erb": ["ruby", "html"],
    ".pl": ["perl"], ".pm": ["perl"],
    ".r": ["r"], ".rmd": ["r"],
    ".ex": ["elixir"], ".exs": ["elixir"], ".heex": ["elixir", "html"], ".erl": ["elixir"], ".hrl": ["elixir"],
    ".hs": ["haskell"], ".lhs": ["haskell"],
    ".lua": ["lua"],
    ".cbl": ["cobol"], ".cob": ["cobol"], ".cpy": ["cobol"],
    ".bas": ["vba"], ".vba": ["vba"], ".frm": ["vba"],
    ".trigger": ["apex"], ".apex": ["apex"],
    ".sol": ["solidity"],
    ".js": ["javascript"], ".mjs": ["javascript", "nodejs"], ".cjs": ["javascript", "nodejs"],
    ".jsx": ["javascript", "react"],
    ".ts": ["javascript", "typescript"], ".mts": ["javascript", "typescript", "nodejs"],
    ".tsx": ["javascript", "typescript", "react"],
    ".vue": ["javascript", "vue"],
    ".svelte": ["javascript", "svelte"],
    ".html": ["html"], ".htm": ["html"],
    ".css": ["css"], ".scss": ["css"], ".sass": ["css"], ".less": ["css"],
    ".graphql": ["graphql"], ".gql": ["graphql"],
    ".proto": ["protobuf"],
    ".sql": ["sql"],
    ".cql": ["cassandra"],
    ".prisma": ["prisma"],
    ".sh": ["shell"], ".bash": ["shell"], ".ps1": ["shell"], ".psm1": ["shell"],
    ".tf": ["terraform"],
    ".bicep": ["bicep"],
}

_YAML = (".yml", ".yaml")
_NOT_CODE = (".md", ".txt", ".rst", ".adoc")
_NODE_DIRS = {"server", "api", "routes", "controllers", "middleware", "middlewares", "backend", "lambda", "functions"}
_ANGULAR = re.compile(r"\.(component|service|module|directive|pipe|guard|resolver|interceptor)\.(ts|html)$")
_FLYWAY = re.compile(r"^[VU]\d+([._]\d+)*__.+\.sql$|^R__.+\.sql$", re.IGNORECASE)


def _m(pattern: str) -> re.Pattern:
    return re.compile(pattern, re.MULTILINE)


# Markers found in a changed file's contents or diff. Each adds its packs.
_MARKERS: list[tuple[list[str], re.Pattern]] = [
    (["spring"], _m(r"org\.springframework|@SpringBootApplication|@RestController\b")),
    (["django"], _m(r"^\s*(from|import) django\b")),
    (["flask"], _m(r"^\s*(from|import) flask\b")),
    (["fastapi"], _m(r"^\s*(from|import) fastapi\b")),
    (["nextjs"], _m(r"""from ['"]next/|require\(['"]next/|^['"]use (client|server)['"]""")),
    (["jquery"], _m(r"""\bjQuery\b|\$\(document\)|from ['"]jquery['"]|jquery[\w.-]*\.js""")),
    (["nodejs"], _m(r"""require\(['"](node:)?(express|fs|child_process|http|path)['"]\)|from ['"](node:[\w/]+|express|fastify|koa|@nestjs/[\w-]+|fs|child_process)['"]""")),
    (["rails"], _m(r"ActiveRecord::|ApplicationController\b|ApplicationRecord\b|Rails\.application")),
    (["hibernate"], _m(r"\b(javax|jakarta)\.persistence\b|\borg\.hibernate\b")),
    (["entityframework"], _m(r"Microsoft\.EntityFrameworkCore|\bDbContext\b|\bMigrationBuilder\b")),
    (["sqlalchemy"], _m(r"\bsqlalchemy\b|^\s*from alembic import")),
    (["sequelize"], _m(r"""['"]sequelize['"]|\bnew Sequelize\(""")),
    (["typeorm"], _m(r"""['"]typeorm['"]""")),
    (["prisma"], _m(r"@prisma/client|\bPrismaClient\b")),
    (["knex"], _m(r"""['"]knex['"]|\bknex\.(schema|raw)\b""")),
    (["liquibase"], _m(r"databaseChangeLog|^--\s*liquibase formatted sql")),
    (["mongodb"], _m(r"\bmongoose\b|\bpymongo\b|\bMongoClient\b|mongodb(\+srv)?://|data\.mongodb|MongoDB\.Driver|go\.mongodb\.org")),
    (["redis"], _m(r"(?i)\bioredis\b|^\s*import redis\b|\bStackExchange\.Redis\b|\bJedis\b|\bRedisTemplate\b|redis://|['\"]redis['\"]|go-redis")),
    (["cassandra"], _m(r"com\.datastax|cassandra-driver|\bgocql\b|^\s*from cassandra\b")),
    (["dynamodb"], _m(r"(?i)\bdynamodb\b")),
    (["elasticsearch"], _m(r"(?i)\belasticsearch\b|\bopensearch\b")),
    (["sqlserver"], _m(r"(?i)\bNVARCHAR\b|\bdbo\.|@@ROWCOUNT|@@IDENTITY|\bSCOPE_IDENTITY\b|\bsp_executesql\b|^\s*GO\s*$|jdbc:sqlserver|Microsoft\.Data\.SqlClient|System\.Data\.SqlClient|\bWITH\s*\(NOLOCK\)")),
    (["oracle"], _m(r"(?i)\bVARCHAR2\b|\bNVL\(|\bSYSDATE\b|\bROWNUM\b|\bDBMS_\w+|AUTONOMOUS_TRANSACTION|jdbc:oracle|\boracledb\b|\bcx_Oracle\b|Oracle\.ManagedDataAccess|CREATE\s+OR\s+REPLACE\s+PACKAGE")),
    (["postgres"], _m(r"(?i)\bJSONB\b|\bBIGSERIAL\b|LANGUAGE\s+plpgsql|jdbc:postgresql|\bpsycopg2?\b|\bNpgsql\b|postgres(ql)?://|\bILIKE\b|CREATE\s+EXTENSION|from ['\"]pg['\"]")),
    (["mysql"], _m(r"(?i)\bAUTO_INCREMENT\b|\bENGINE\s*=\s*InnoDB|jdbc:mysql|\bpymysql\b|['\"]mysql2?['\"]|MySqlConnector|MySql\.Data|mysql://|\bmariadb\b")),
    (["sqlite"], _m(r"(?i)\bsqlite3?\b|\bAUTOINCREMENT\b")),
    (["graphql"], _m(r"""\bgql`|graphql-tag|@apollo/|\bgraphene\b|HotChocolate|^\s*type (Query|Mutation)\s*\{""")),
    (["mybatis"], _m(r"org\.apache\.ibatis|<mapper\s+namespace=|<sqlMap\b|\bmybatis\b")),
    (["android"], _m(r"^\s*import (android|androidx)\.|<manifest\b[^>]*xmlns:android")),
    (["apex"], _m(r"(?i)\b(with|without|inherited) sharing\b|@AuraEnabled\b|\bDatabase\.query\(")),
    (["kafka"], _m(r"org\.apache\.kafka|springframework\.kafka|springframework\.amqp|\bKafkaListener\b|\bKafkaTemplate\b|\bkafkajs\b|confluent_kafka|Confluent\.Kafka|IBM/sarama|Shopify/sarama|segmentio/kafka-go|\bamqplib\b|\bRabbitTemplate\b|@RabbitListener|\bpika\b")),
    (["spark"], _m(r"\bpyspark\b|org\.apache\.spark|\bSparkSession\b")),
    (["airflow"], _m(r"^\s*(from|import) airflow\b")),
    (["dbt"], _m(r"\{\{\s*(ref|source)\(")),
    (["db2"], _m(r"(?i)jdbc:db2|\bibm_db\b|\bSYSIBM\.|\bSYSCAT\.|\bWITH\s+UR\b")),
    (["snowflake"], _m(r"(?i)snowflake|\bCREATE\s+(OR\s+REPLACE\s+)?(WAREHOUSE|STAGE)\b|\bVARIANT\b")),
    (["bigquery"], _m(r"(?i)google\.cloud\s*(import\s+)?bigquery|@google-cloud/bigquery|cloud\.google\.com/go/bigquery|`[\w-]+\.[\w-]+\.[\w-]+`")),
]

_DEPENDENCY_FILES = {
    "pom.xml", "package.json", "pyproject.toml", "Pipfile", "setup.py", "setup.cfg", "go.mod", "Gemfile",
    "Cargo.toml", "composer.json", "packages.config", "Directory.Packages.props", "build.gradle",
    "build.gradle.kts", "libs.versions.toml", "build.sbt", "mix.exs", "pubspec.yaml", "Podfile",
}
_TEST_DIRS = {"test", "tests", "__tests__", "spec", "specs", "testing", "it"}
_TEST_FILE = re.compile(
    r"(Tests?|IT|Spec)\.(java|kt|scala|groovy|cs|vb|fs|swift)$|^test_.+\.py$|_test\.(py|go|rb|exs)$"
    r"|\.(test|spec)\.(js|jsx|ts|tsx|mjs|cjs)$|_spec\.rb$"
)

_YAML_MARKERS: list[tuple[list[str], re.Pattern]] = [
    (["openapi"], _m(r"""^\s*['"]?(openapi|swagger)['"]?\s*:\s*['"]?\d""")),
    (["cloudformation"], _m(r"""AWSTemplateFormatVersion|['"]?Type['"]?\s*:\s*['"]?AWS::\w+""")),
    (["helm"], _m(r"\{\{-?\s*\.Values\b|\{\{-?\s*include\b")),
    (["ansible"], _m(r"^\s*-?\s*hosts:\s*\S+|^\s*-?\s*(ansible\.builtin\.|become:)")),
    (["azure-pipelines"], _m(r"^\s*vmImage:|^\s*-\s*task:\s*\w+@\d")),
]
_K8S_API = _m(r"^apiVersion:\s*\S+")
_K8S_KIND = _m(r"^kind:\s*\S+")


_JS = ["**/*.js", "**/*.jsx", "**/*.mjs", "**/*.cjs", "**/*.ts", "**/*.tsx", "**/*.mts"]
_YAML_JSON = ["**/*.yml", "**/*.yaml", "**/*.json"]
# File globs for packs that are not (only) tied to file extensions. Used for the
# applyTo setting of exported Copilot instruction files.
_EXTRA_GLOBS: dict[str, list[str]] = {
    "spring": ["**/*.java", "**/*.kt", "**/application*.properties", "**/application*.yml", "**/application*.yaml"],
    "hibernate": ["**/*.java", "**/*.kt"],
    "mybatis": ["**/*.java", "**/*.xml"],
    "android": ["**/*.java", "**/*.kt", "**/AndroidManifest.xml"],
    "django": ["**/*.py", "**/*.html"],
    "flask": ["**/*.py", "**/*.html"],
    "fastapi": ["**/*.py"],
    "sqlalchemy": ["**/*.py"],
    "airflow": ["**/*.py"],
    "spark": ["**/*.py", "**/*.scala", "**/*.java"],
    "rails": ["**/*.rb", "**/*.erb"],
    "entityframework": ["**/*.cs"],
    "nodejs": _JS + ["**/package.json"],
    "nextjs": _JS + ["**/next.config.*"],
    "angular": ["**/*.ts", "**/*.html"],
    "jquery": ["**/*.js", "**/*.html"],
    "sequelize": _JS, "typeorm": _JS, "knex": _JS,
    "prisma": _JS,
    "flyway": ["**/*.sql"],
    "liquibase": ["**/*changelog*"],
    "dbt": ["**/*.sql", "**/*.yml"],
    "apex": ["**/*.cls"],
    "tests": ["**/*Test.*", "**/*Tests.*", "**/*IT.*", "**/*Spec.*", "**/test_*.py", "**/*_test.*",
              "**/*.test.*", "**/*.spec.*", "**/*_spec.rb", "**/test/**", "**/tests/**", "**/__tests__/**"],
    "dependencies": ["**/pom.xml", "**/package.json", "**/requirements*.txt", "**/pyproject.toml", "**/Pipfile",
                     "**/setup.py", "**/*.csproj", "**/*.vbproj", "**/*.fsproj", "**/packages.config",
                     "**/Directory.Packages.props", "**/go.mod", "**/Gemfile", "**/Cargo.toml", "**/composer.json",
                     "**/build.gradle", "**/build.gradle.kts", "**/libs.versions.toml", "**/pubspec.yaml"],
    "gradle": ["**/*.gradle", "**/*.gradle.kts", "**/gradle.properties"],
    "docker": ["**/Dockerfile", "**/Dockerfile.*", "**/*.dockerfile"],
    "jenkins": ["**/Jenkinsfile", "**/*.jenkinsfile"],
    "groovy": ["**/Jenkinsfile"],
    "github-actions": [".github/workflows/**", "**/action.yml", "**/action.yaml"],
    "gitlab-ci": ["**/.gitlab-ci.yml", ".gitlab/**"],
    "azure-pipelines": ["**/azure-pipelines*.yml", "**/*.yml", "**/*.yaml"],
    "kubernetes": ["**/*.yml", "**/*.yaml"],
    "helm": ["**/*.yml", "**/*.yaml", "**/*.tpl"],
    "ansible": ["**/*.yml", "**/*.yaml"],
    "openapi": _YAML_JSON,
    "cloudformation": _YAML_JSON,
}


def pack_globs(name: str) -> list[str]:
    """File globs a pack applies to; ["**"] for packs that can apply to any file (databases, messaging)."""
    globs = [f"**/*{ext}" for ext, packs in _EXTENSIONS.items() if name in packs]
    globs += [g for g in _EXTRA_GLOBS.get(name, []) if g not in globs]
    return globs or ["**"]


def detect_packs(paths: list[str], texts: dict[str, str] | None = None) -> list[str]:
    """Pick rule packs from changed paths and (optionally) their contents, in PACKS order."""
    texts = texts or {}
    found: set[str] = set()
    for path in paths:
        p = PurePosixPath(path)
        name, lower, suffix = p.name, path.lower(), p.suffix.lower()
        dirs = {part.lower() for part in p.parts[:-1]}
        found.update(_EXTENSIONS.get(suffix, []))

        # File names and folders
        if _ANGULAR.search(name) or name == "angular.json":
            found.update(["javascript", "typescript", "angular"])
        if _FLYWAY.match(name) or "db/migration" in lower:
            found.update(["sql", "flyway"])
        if re.search(r"changelog.*\.(xml|ya?ml|json|sql)$", name, re.IGNORECASE):
            found.add("liquibase")
        if "alembic" in dirs or "/alembic/versions/" in f"/{lower}":
            found.add("sqlalchemy")
        if "db/migrate/" in lower and suffix == ".rb":
            found.add("rails")
        if "prisma" in dirs:
            found.add("prisma")
        # package.json alone does not mean a Node back end: front-end apps have one too.
        if suffix in (".js", ".ts") and _NODE_DIRS & dirs:
            found.add("nodejs")
        if re.match(r"next\.config\.(js|mjs|cjs|ts)$", name):
            found.update(["javascript", "nextjs"])
        if name in ("build.gradle.kts", "settings.gradle.kts") or name == "gradle.properties":
            found.add("gradle")
        if name in _DEPENDENCY_FILES or re.match(r"requirements.*\.txt$", name) or (
            suffix in (".csproj", ".vbproj", ".fsproj") and "PackageReference" in texts.get(path, "")
        ):
            found.add("dependencies")
        if name == "pom.xml":
            found.add("java")
        if _TEST_FILE.search(name) or (_TEST_DIRS & dirs and suffix in _EXTENSIONS):
            found.add("tests")
        if name == "AndroidManifest.xml":
            found.add("android")
        if name == "dbt_project.yml":
            found.add("dbt")
        if name == "Dockerfile" or name.startswith("Dockerfile.") or name.endswith(".dockerfile"):
            found.add("docker")
        if name == "Jenkinsfile" or name.endswith(".jenkinsfile") or name.endswith(".Jenkinsfile"):
            found.update(["groovy", "jenkins"])
        if suffix in _YAML or suffix == ".json":
            if lower.startswith(".github/workflows/") or name in ("action.yml", "action.yaml"):
                found.add("github-actions")
            if name in (".gitlab-ci.yml", ".gitlab-ci.yaml") or lower.startswith(".gitlab/"):
                found.add("gitlab-ci")
            if name.startswith("azure-pipelines"):
                found.add("azure-pipelines")
            if re.match(r"(openapi|swagger)\b", name, re.IGNORECASE):
                found.add("openapi")
            if name in ("Chart.yaml", "Chart.yml") or ("templates" in dirs and "charts" in dirs):
                found.add("helm")
            if name.startswith("playbook") or {"roles", "playbooks"} & dirs:
                found.add("ansible")
            if name.startswith("kustomization"):
                found.add("kubernetes")

        # Contents
        text = texts.get(path, "")
        if not text or suffix in _NOT_CODE:
            continue
        for packs, pattern in _MARKERS:
            if pattern.search(text):
                found.update(packs)
        if suffix in _YAML or suffix == ".json":
            for packs, pattern in _YAML_MARKERS:
                if pattern.search(text):
                    found.update(packs)
            if suffix in _YAML and _K8S_API.search(text) and _K8S_KIND.search(text) and "AWSTemplateFormatVersion" not in text:
                found.add("kubernetes")
    return [name for name in PACKS if name in found]
