package handler

import (
	"context"
	"net/http"
	"net/http/httptest"
	"new_prog/internal/config"
	"new_prog/internal/domain"
	"new_prog/internal/service"
	"strings"
	"testing"
)

type authServiceStub struct {
	registered *domain.Admin
}

func (a *authServiceStub) Register(ctx context.Context, admin domain.Admin) error {
	a.registered = &admin
	return nil
}

func (a *authServiceStub) Login(ctx context.Context, admin domain.Admin) (string, error) {
	return "", nil
}

func setupTestKey(t *testing.T) {
	t.Helper()
	service.GenerateKey(&config.MedhubDB{SecretKey: "handler-test-secret"})
}

func okHandler() http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusNoContent)
	})
}

func serveWithToken(t *testing.T, h http.Handler, token string) int {
	t.Helper()
	r := httptest.NewRequest(http.MethodPost, "/protected", nil)
	if token != "" {
		r.Header.Set("Authorization", "Bearer "+token)
	}
	w := httptest.NewRecorder()
	h.ServeHTTP(w, r)
	return w.Code
}

func TestRequireService_AcceptsServiceToken(t *testing.T) {
	setupTestKey(t)
	token, err := service.GenerateServiceToken(service.LimiterScope)
	if err != nil {
		t.Fatal(err)
	}

	code := serveWithToken(t, RequireService(service.LimiterScope, okHandler()), token)

	if code != http.StatusNoContent {
		t.Fatalf("status = %d, expected %d", code, http.StatusNoContent)
	}
}

func TestRequireService_RejectsMissingAndAdminTokens(t *testing.T) {
	setupTestKey(t)
	adminToken, err := service.GenerateToken(1)
	if err != nil {
		t.Fatal(err)
	}
	protected := RequireService(service.LimiterScope, okHandler())

	for name, token := range map[string]string{"missing": "", "admin": adminToken} {
		if code := serveWithToken(t, protected, token); code != http.StatusUnauthorized {
			t.Errorf("%s token: status = %d, expected %d", name, code, http.StatusUnauthorized)
		}
	}
}

func TestRequireAdmin_AcceptsAdminTokenAndRejectsServiceToken(t *testing.T) {
	setupTestKey(t)
	adminToken, err := service.GenerateToken(1)
	if err != nil {
		t.Fatal(err)
	}
	serviceToken, err := service.GenerateServiceToken(service.LimiterScope)
	if err != nil {
		t.Fatal(err)
	}
	protected := RequireAdmin(okHandler())

	if code := serveWithToken(t, protected, adminToken); code != http.StatusNoContent {
		t.Errorf("admin token: status = %d, expected %d", code, http.StatusNoContent)
	}
	if code := serveWithToken(t, protected, serviceToken); code != http.StatusUnauthorized {
		t.Errorf("service token: status = %d, expected %d", code, http.StatusUnauthorized)
	}
}

func registerRequest(token string) *http.Request {
	r := httptest.NewRequest(
		http.MethodPost,
		"/admin/register",
		strings.NewReader(`{"login":"admin","password":"secret"}`),
	)
	if token != "" {
		r.Header.Set(RegistrationTokenHeader, token)
	}
	return r
}

func TestRegister_DisabledWithoutConfiguredToken(t *testing.T) {
	stub := &authServiceStub{}
	h := NewAuthHandler(stub, "")
	w := httptest.NewRecorder()

	h.Register(w, registerRequest("anything"))

	if w.Code != http.StatusForbidden {
		t.Fatalf("status = %d, expected %d", w.Code, http.StatusForbidden)
	}
	if stub.registered != nil {
		t.Fatal("admin was registered while registration is disabled")
	}
}

func TestRegister_RejectsWrongToken(t *testing.T) {
	stub := &authServiceStub{}
	h := NewAuthHandler(stub, "bootstrap-token")
	w := httptest.NewRecorder()

	h.Register(w, registerRequest("wrong-token"))

	if w.Code != http.StatusUnauthorized {
		t.Fatalf("status = %d, expected %d", w.Code, http.StatusUnauthorized)
	}
	if stub.registered != nil {
		t.Fatal("admin was registered with a wrong token")
	}
}

func TestRegister_AcceptsValidToken(t *testing.T) {
	stub := &authServiceStub{}
	h := NewAuthHandler(stub, "bootstrap-token")
	w := httptest.NewRecorder()

	h.Register(w, registerRequest("bootstrap-token"))

	if w.Code != http.StatusCreated {
		t.Fatalf("status = %d, expected %d", w.Code, http.StatusCreated)
	}
	if stub.registered == nil || stub.registered.Login != "admin" {
		t.Fatalf("registered admin = %+v, expected login %q", stub.registered, "admin")
	}
}
