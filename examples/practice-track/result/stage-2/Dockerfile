FROM golang:1.26-alpine AS build
WORKDIR /src
COPY go.mod main.go ./
COPY internal ./internal
COPY web ./web
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/counter .

FROM scratch
COPY --from=build /out/counter /counter
USER 65532:65532
EXPOSE 8080
ENTRYPOINT ["/counter"]
