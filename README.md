# infra

배포 설정(k8s 매니페스트) 저장소입니다. Argo CD가 이 저장소를 보고 홈서버의 k3s에 자동으로 맞춥니다.

## 구조

| 경로 | 내용 |
|---|---|
| `apps/backend/` | 백엔드 서버 배포 설정(Deployment, Service, Ingress)과 캐시용 Redis(`redis.yaml`). 네임스페이스는 `backend` |
| `apps/monitoring/` | 로그 조회용 Loki, Promtail, Grafana 배포 설정. 네임스페이스는 `monitoring` |
| `argocd/backend.yaml` | Argo CD에게 `apps/backend`를 보라고 알리는 설정. 클러스터에 한 번만 적용 |
| `argocd/monitoring.yaml` | Argo CD에게 `apps/monitoring`을 보라고 알리는 설정. 클러스터에 한 번만 적용 |

## 외부 접속

`https://swyp16th.duckdns.org` → 공유기(443) → 홈서버 k3s의 Traefik(k3s 내장 Ingress 컨트롤러) → `apps/backend/ingress.yaml` → backend 서비스.

`https://api.moit.seoul.kr`도 같은 backend 서비스로 연결됩니다. 프론트(`https://moit.seoul.kr`)와 같은 사이트(same-site)라서 세션 쿠키를 `SameSite=Lax`로 씁니다(`deployment.yaml`의 `SESSION_COOKIE_SAME_SITE`). 그래서 다른 사이트(github.io 배포본, `swyp16th.duckdns.org`를 직접 부르는 화면)에서는 로그인 쿠키가 오가지 않습니다. 가비아 DNS에서 `api` CNAME이 `swyp16th.duckdns.org`를 가리킵니다.

- **https만 열려 있습니다.** 공유기에서 80 포트는 열지 않았으므로 `http://` 주소는 밖에서 접속되지 않습니다. 의도한 상태입니다.
- 도메인은 DuckDNS(`swyp16th.duckdns.org`)로, 홈서버의 공인 IP를 가리킵니다. `api.moit.seoul.kr`은 DuckDNS 주소를 CNAME으로 따라가므로 공인 IP가 바뀌어도 따로 고칠 것이 없습니다.
- k3s는 Traefik과 servicelb(80·443을 노드에 연결)를 켠 상태로 돌아야 합니다. k3s를 다시 설치할 때 `--disable=traefik`, `--disable=servicelb`를 넣지 마세요.
- **실제 클라이언트 IP 보존(`externalTrafficPolicy: Local`, 이 레포 밖 홈서버 설정)**: 기본 k3s `traefik` Service는 `externalTrafficPolicy: Cluster`로 동작해 `svclb` SNAT 과정에서 모든 외부 IP가 사설 대역(`10.42.x.x`)으로 바뀌어 백엔드 레이트 리밋이 전체 합산으로 걸릴 수 있습니다. 홈서버 재설치 시 `/var/lib/rancher/k3s/server/manifests/traefik-config.yaml`에 아래 `HelmChartConfig`를 두어 실제 공인 IP가 `X-Forwarded-For`로 전달되게 유지합니다:
  ```yaml
  apiVersion: helm.cattle.io/v1
  kind: HelmChartConfig
  metadata:
    name: traefik
    namespace: kube-system
  spec:
    valuesContent: |-
      service:
        spec:
          externalTrafficPolicy: Local
  ```

### 인증서(이 레포에 없음)
인증서는 비밀 정보라 이 레포에 두지 않고 **홈서버에서** 관리합니다.
- `acme.sh`가 DuckDNS DNS 확인 방식으로 Let's Encrypt 인증서를 받습니다. 포트를 쓰지 않습니다.
- 인증서는 두 개입니다.
  - `swyp16th.duckdns.org`: `/etc/ssl/home-server` → `backend-tls`(backend), `monitoring-tls`(monitoring) 시크릿
  - `api.moit.seoul.kr`: `/etc/ssl/moit-api` → `backend-tls-moit`(backend) 시크릿. 가비아 DNS의 `_acme-challenge.api` CNAME이 `_acme-challenge.swyp16th.duckdns.org.`를 가리켜서, acme.sh 별칭 모드(`--challenge-alias swyp16th.duckdns.org`)로 DuckDNS TXT만 바꿔 발급·갱신합니다. 이 CNAME을 지우면 갱신이 실패합니다.
- systemd 타이머 `home-server-cert-renew`가 매일 `/usr/local/sbin/renew-duckdns-cert`를 실행해 두 인증서를 차례로 확인하고, 만료 30일 전에 갱신합니다. DuckDNS TXT는 값 하나만 담으므로 동시에 갱신하지 않습니다.
- 갱신되면 `/usr/local/sbin/sync-backend-tls-secret`이 위 시크릿들을 다시 넣고, 각 Ingress가 그것을 씁니다.
- DuckDNS 토큰 파일(`/etc/acme.sh/duckdns-token`), 갱신·동기화 스크립트, systemd 타이머는 홈서버에만 있고 이 레포에는 없습니다. `api.moit.seoul.kr` 인증서는 2026-12-08에 `--challenge-alias swyp16th.duckdns.org --server letsencrypt`로 처음 발급했고, 이후 갱신은 acme.sh가 저장한 설정으로 위 타이머가 처리합니다.
- 수동 갱신: 홈서버에서 `sudo CERT_RENEW_FORCE=1 /usr/local/sbin/renew-duckdns-cert`.

## 외부 헬스 체크 알림

GitHub Actions의 `External health monitor`가 외부에서 5분마다 `/health`를 확인합니다. 한 실행에서 3회 연속 실패하면 Discord로 알리며, 장애가 계속되면 다음 실행에서도 알립니다. 예약 실행은 지연되거나 누락될 수 있고, 공개 저장소에 60일간 활동이 없으면 자동 중지될 수 있습니다.

- 저장소 Settings > Secrets and variables > Actions에 `DISCORD_HEALTH_WEBHOOK`을 등록합니다. 웹훅 주소는 비밀이므로 코드나 문서에 적지 않습니다.
- Actions > External health monitor > Run workflow에서 `test_notification`을 켜면 정상일 때 실제 장애가 아닌 테스트 알림을 보냅니다. 헬스 체크가 실패하면 테스트 대신 장애 알림을 보냅니다.
- 감시 실행이나 Discord 전송 자체가 실패하면 GitHub Actions 실행도 실패합니다. 이때 Discord 알림이 도착한다고 보장할 수 없습니다.

## 로그 모니터링 (Grafana + Loki)

- 접속 주소: `https://swyp16th.duckdns.org/grafana` (회원가입·익명 접속 비활성, 로그인 필수)
- 수집 대상: `backend`, `argocd`, `kube-system`(Traefik 컨트롤러/오류 로그) 파드 로그를 Promtail이 수집해 Loki(`local-path` 10Gi PVC, 14일 보관)에 저장합니다.
  - Promtail(`grafana/promtail:3.6.11`)은 `NetworkPolicy`로 보호되는 내부 통신에만 쓰이며, 추후 교체 시 Grafana Alloy로 전환할 수 있습니다.
  - ConfigMap(`loki-config`, `promtail-config`, `grafana-provisioning`)을 수정한 뒤에는 파드가 자동 재시작되지 않으므로 `sudo k3s kubectl -n monitoring rollout restart deploy/loki deploy/grafana ds/promtail`을 실행해야 반영됩니다.
- **관리자 시크릿(`grafana-admin`, 홈서버에서 직접 생성)**: 비밀이라 이 레포에 두지 않습니다. 시크릿이 없으면 Grafana 파드는 기동되지 않습니다. 최초 기동 후 비밀번호를 바꿀 때는 시크릿 수정만으로 DB가 바뀌지 않으므로 파드 안에서 `grafana cli admin reset-admin-password` 또는 Grafana UI에서 변경하세요.
  ```bash
  # 홈서버에서(bash). 비밀번호는 명령 인자가 아니라 파일 디스크립터로 넘겨 프로세스 목록에 남지 않게 합니다.
  set -euo pipefail
  K="sudo k3s kubectl -n monitoring"
  read -r -p "Grafana Admin User [admin]: " G_USER
  G_USER=${G_USER:-admin}
  read -rs -p "Grafana Admin Password: " G_PASS; echo
  $K create secret generic grafana-admin \
    --from-file=ADMIN_USER=<(printf %s "$G_USER") \
    --from-file=ADMIN_PASSWORD=<(printf %s "$G_PASS") \
    --dry-run=client -o yaml | $K apply --server-side --force-conflicts --field-manager=grafana-admin-secret -f -
  unset G_USER G_PASS
  $K rollout restart deploy/grafana
  ```

## DB·Redis 연결

- **Redis**: `apps/backend/redis.yaml`. 캐시용이라 디스크에 저장하지 않고(재시작하면 비워짐) 메모리를 64MB로 제한합니다. 비밀번호가 없어서 NetworkPolicy로 같은 네임스페이스의 `app: backend` 파드에서 오는 연결만 허용합니다(노드 자체나 `hostNetwork` 파드는 쿠버네티스 정책의 대상 밖일 수 있어 절대적인 차단은 아닙니다). backend는 `REDIS_URL=redis://redis:6379`로 접속합니다.
- **Supabase Postgres**: backend는 `DATABASE_URL`(트랜잭션 풀러 주소)을 시크릿 `backend-db`에서 읽습니다. 비밀이라 이 레포에 값을 두지 않고 **홈서버에서 직접** 만듭니다. 시크릿이 없어도 backend는 뜨지만 `/health`가 `db: down`(503)을 돌려줍니다.
  ```bash
  # 홈서버에서(bash). 주소는 명령 인자가 아니라 표준입력으로만 넘겨서 화면·셸 기록·프로세스 목록에 남지 않게 합니다.
  # apply는 --server-side로 하고 필드 매니저 이름을 따로 줘야 값이 last-applied-configuration 주석에 한 번 더 복사되지 않습니다.
  set -euo pipefail
  K="sudo k3s kubectl -n backend"
  # 예전에 일반 kubectl apply로 만든 시크릿이 있으면 그 주석부터 지웁니다(없으면 건너뜀).
  if $K get secret backend-db >/dev/null 2>&1; then
    $K annotate secret backend-db kubectl.kubernetes.io/last-applied-configuration-
  fi
  read -rs -p "DATABASE_URL: " URL; echo
  printf %s "$URL" | $K create secret generic backend-db --from-file=DATABASE_URL=/dev/stdin --dry-run=client -o yaml \
    | $K apply --server-side --force-conflicts --field-manager=backend-db-secret -f -
  unset URL
  $K rollout restart deploy/backend   # 환경 변수는 파드가 시작할 때만 읽습니다
  ```
  같은 명령으로 값을 바꿀 수 있습니다(바꾼 뒤에도 `rollout restart` 필요). 중간에 실패하면 `set -e`로 멈추고 재시작까지 가지 않습니다.
- 마이그레이션용 `DIRECT_URL`(세션 풀러, IPv4 가능)은 파드가 아니라 마이그레이션을 실행하는 곳에서 씁니다. 첫 모델이 생길 때 실행 방법을 정합니다.
- 확인: `curl https://swyp16th.duckdns.org/health` → `{"status":"ok","db":"up","redis":"up"}`.

## 새 버전 배포

backend 레포 `main`에 병합되고 CI가 이미지를 올리면, `deploy` 작업이 이 레포 `apps/backend/deployment.yaml`의 `image` 태그를 **그 커밋의 SHA**로 바꿔 `main`에 바로 커밋합니다(작성자 `backend-ci`). Argo CD가 그것을 보고(기본 설정에서 보통 3분 안팎) 자동으로 배포합니다. 사람이 태그를 고칠 필요는 없습니다.

- `deploy`는 한 번에 하나씩 줄을 서서 돕니다(대기 작업은 취소되지 않고 최대 100개까지 보존). 각 실행은 **지금 배포된 커밋보다 앞선 커밋일 때만** 바꿉니다. 늦게 끝난 옛 실행이나 재실행이 새 버전을 옛 버전으로 되돌리지 못하고, 같거나 더 오래된 커밋이면 건너뜁니다.
- 최신 커밋의 CI가 실패하면 그 커밋은 배포되지 않고, 그 앞의 정상 커밋은 자기 실행에서 배포됩니다.
- 현재 태그가 커밋 SHA가 아니거나 backend에 없는 커밋이라 비교할 수 없으면 `deploy`가 실패합니다. 이때는 사람이 확인해야 합니다.

**병합했다고 바로 배포된 것은 아니니, 마지막에 항상 실제 최종 상태를 직접 확인하세요.**
1. backend 레포 Actions의 **최신 실행**에서 `check`, `image`, `publish`, `deploy`가 모두 성공했는지
2. 이 레포 `deployment.yaml`의 `image` 태그가 backend `main`에서 CI가 성공한 최신 커밋의 SHA와 같은지
3. Argo CD 앱 `backend`가 이 레포 `main`의 최신 커밋을 보고 있고(Revision) Synced / Healthy인지. Synced / Healthy만 보면 이전 버전이 정상으로 돌고 있는 것을 배포 완료로 착각할 수 있습니다.

### 이전 버전으로 되돌리기
- 가장 안전한 방법은 backend에서 문제가 된 커밋을 되돌리는(revert) PR을 병합하는 것입니다. 되돌림 커밋은 문제 커밋보다 앞선 커밋이라 위 자동 배포가 그대로 배포합니다.
- 급하면 이 레포의 `image` 태그를 이전 커밋 SHA로 바꾸는 PR을 올리고 **병합**합니다. 병합해야 Argo CD가 반영합니다. 다만 이 경우 자동 배포는 롤백한 버전보다 앞선 커밋을 다시 배포할 수 있으니 조심하세요.
  - backend Actions에 진행 중인 실행이 있으면 그 `deploy`가 끝나면서 태그를 그 커밋으로 바꿀 수 있습니다. 먼저 진행 중인 실행이 없는지 확인하세요.
  - 롤백 뒤 backend에서 이전 실행을 **다시 실행(re-run)**하거나 새 커밋이 병합되어 CI가 성공하면, 그 커밋이 롤백한 버전보다 앞서므로 문제가 있던 버전이 다시 배포될 수 있습니다. backend에 되돌림(revert)을 먼저 병합하고, 그 전에는 재실행하거나 다른 병합을 하지 마세요.
- backend 쪽 시크릿 `INFRA_DEPLOY_KEY`(이 레포의 쓰기 가능한 배포 키와 짝)가 없으면 태그 갱신이 실패합니다.

브랜치·커밋·PR 규칙은 backend 레포의 `CONTRIBUTING.md`와 같습니다.
