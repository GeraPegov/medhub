package handler

import (
	"context"
	"net/http"
	"net/http/httptest"
	"new_prog/internal/domain"
	"strings"
	"testing"
)

type moderationServiceStub struct {
	err           error
	listStatus    string
	updatedID     int
	updatedFields domain.ModerationUpdate
}

func (m *moderationServiceStub) List(ctx context.Context, status string) ([]domain.ModerationArticle, error) {
	m.listStatus = status
	return []domain.ModerationArticle{{Id: 1, Title: "Статья"}}, m.err
}

func (m *moderationServiceStub) Get(ctx context.Context, id int) (domain.ModerationArticle, error) {
	return domain.ModerationArticle{Id: id}, m.err
}

func (m *moderationServiceStub) Update(ctx context.Context, id int, update domain.ModerationUpdate) error {
	m.updatedID = id
	m.updatedFields = update
	return m.err
}

func (m *moderationServiceStub) Publish(ctx context.Context, id int) error { return m.err }
func (m *moderationServiceStub) Reject(ctx context.Context, id int) error  { return m.err }

func moderationRequest(method, body string) *http.Request {
	r := httptest.NewRequest(method, "/admin/moderation/articles/7", strings.NewReader(body))
	r.SetPathValue("id", "7")
	return r
}

func TestModerationList_PassesStatusAndReturnsJSON(t *testing.T) {
	stub := &moderationServiceStub{}
	h := NewModerationHandler(stub)
	r := httptest.NewRequest(http.MethodGet, "/admin/moderation/articles?status=rejected", nil)
	w := httptest.NewRecorder()

	h.List(w, r)

	if w.Code != http.StatusOK {
		t.Fatalf("status = %d, expected %d", w.Code, http.StatusOK)
	}
	if stub.listStatus != "rejected" {
		t.Fatalf("status filter = %q, expected %q", stub.listStatus, "rejected")
	}
	if !strings.Contains(w.Body.String(), `"article_id":1`) {
		t.Fatalf("unexpected body: %s", w.Body.String())
	}
}

func TestModerationUpdate_DecodesBodyAndReturnsNoContent(t *testing.T) {
	stub := &moderationServiceStub{}
	h := NewModerationHandler(stub)
	body := `{"title":"Новый","preview":"Описание","content":"Текст","tags":["сон"],"difficulty":"hard"}`
	w := httptest.NewRecorder()

	h.Update(w, moderationRequest(http.MethodPut, body))

	if w.Code != http.StatusNoContent {
		t.Fatalf("status = %d, expected %d", w.Code, http.StatusNoContent)
	}
	if stub.updatedID != 7 || stub.updatedFields.Difficulty != "hard" || stub.updatedFields.Tags[0] != "сон" {
		t.Fatalf("unexpected update: id=%d fields=%+v", stub.updatedID, stub.updatedFields)
	}
}

func TestModerationUpdate_RejectsBrokenJSON(t *testing.T) {
	h := NewModerationHandler(&moderationServiceStub{})
	w := httptest.NewRecorder()

	h.Update(w, moderationRequest(http.MethodPut, "{not json"))

	if w.Code != http.StatusBadRequest {
		t.Fatalf("status = %d, expected %d", w.Code, http.StatusBadRequest)
	}
}

func TestModerationErrors_MapToHTTPStatuses(t *testing.T) {
	cases := map[string]struct {
		err    error
		status int
	}{
		"not found":           {domain.ErrRowsNotFound, http.StatusNotFound},
		"invalid input":       {domain.ErrInvalidInput, http.StatusBadRequest},
		"difficulty required": {domain.ErrDifficultyRequired, http.StatusUnprocessableEntity},
		"database":            {domain.ErrDatabase, http.StatusInternalServerError},
	}
	for name, tc := range cases {
		t.Run(name, func(t *testing.T) {
			h := NewModerationHandler(&moderationServiceStub{err: tc.err})
			w := httptest.NewRecorder()

			h.Publish(w, moderationRequest(http.MethodPost, ""))

			if w.Code != tc.status {
				t.Fatalf("status = %d, expected %d", w.Code, tc.status)
			}
		})
	}
}

func TestModerationRejectAndPublish_ReturnNoContent(t *testing.T) {
	h := NewModerationHandler(&moderationServiceStub{})
	for name, call := range map[string]func(http.ResponseWriter, *http.Request){
		"publish": h.Publish,
		"reject":  h.Reject,
	} {
		w := httptest.NewRecorder()
		call(w, moderationRequest(http.MethodPost, ""))
		if w.Code != http.StatusNoContent {
			t.Errorf("%s: status = %d, expected %d", name, w.Code, http.StatusNoContent)
		}
	}
}
