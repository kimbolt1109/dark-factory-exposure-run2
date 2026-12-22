# Stage 2 page: design note

One page at `/` with one number and one button. Written before the page was built.

## Layout

A single centred column, the same at every width:

1. a heading, "Shared counter";
2. the number (`data-testid="counter-value"`), the largest thing on the page;
3. the button (`data-testid="increment-button"`), labelled "Add 1";
4. a message line, hidden unless the server cannot be reached.

The number element holds digits and nothing else: no label, unit or grouping.

## States

| State | Number | Message |
|---|---|---|
| Before the first read answers | empty, its space kept so nothing jumps | hidden |
| Loaded | the value from `GET /counter` | hidden |
| After click | the value the `POST` returned | hidden |
| After reload | the server's current value | hidden |
| A request failed (not specified) | unchanged: the last value the server returned, or empty | shown |

The button stays enabled in every state.

## Order of requests

The page sends one request at a time, in the order they were asked for: the first read, then one
`POST` for each click. A click made while a request is in flight waits its turn. So an older
answer can never replace a newer one, and the number is always one the server returned.

## Widths

- **Phone (320 to 430 px):** the column fills the width with 16 px margins. The number scales
  with the window, so 1000000 and more fits on one line. The button spans the column and is at
  least 56 px tall.
- **Desktop (1280 px and up):** the column stays 24 rem wide, centred in the window.

No sideways scrolling at any of these widths. All assets come from the service itself.
