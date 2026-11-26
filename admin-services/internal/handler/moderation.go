package handler

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"new_prog/internal/domain"
)

type ModerationService interface {
	List(context.Context, string) ([]domain.ModerationArticle, error)
	Get(context.Context, int) (domain.ModerationArticle, error)
	Update(context.Context, int, domain.ModerationUpdate) error
	Publish(context.Context, int) error
	Reject(context.Context, int) error
}

type ModerationHandler struct {
	service ModerationService
}

func NewModerationHandler(service ModerationService) *ModerationHandler {
	return &ModerationHandler{service: service}
}

func moderationError(w http.ResponseWriter, err error) {
	switch {
	case errors.Is(err, domain.ErrRowsNotFound):
		responseError(w, http.StatusNotFound, "article not found")
	case errors.Is(err, domain.ErrInvalidInput):
		responseError(w, http.StatusBadRequest, "invalid input")
	case errors.Is(err, domain.ErrDifficultyRequired):
		responseError(w, http.StatusUnprocessableEntity, "difficulty is required to publish")
	default:
		responseError(w, http.StatusInternalServerError, "internal server error")
	}
}

func (h *ModerationHandler) List(w http.ResponseWriter, r *http.Request) {
	articles, err := h.service.List(r.Context(), r.URL.Query().Get("status"))
	if err != nil {
		moderationError(w, err)
		return
	}
	writeJSON(w, http.StatusOK, articles)
}

func (h *ModerationHandler) Get(w http.ResponseWriter, r *http.Request) {
	id, err := pathID(r)
	if err != nil {
		responseError(w, http.StatusBadRequest, "invalid article id")
		return
	}
	article, err := h.service.Get(r.Context(), id)
	if err != nil {
		moderationError(w, err)
		return
	}
	writeJSON(w, http.StatusOK, article)
}

func (h *ModerationHandler) Update(w http.ResponseWriter, r *http.Request) {
	id, err := pathID(r)
	if err != nil {
		responseError(w, http.StatusBadRequest, "invalid article id")
		return
	}
	var update domain.ModerationUpdate
	if err := json.NewDecoder(r.Body).Decode(&update); err != nil {
		responseError(w, http.StatusBadRequest, "invalid request body")
		return
	}
	if err := h.service.Update(r.Context(), id, update); err != nil {
		moderationError(w, err)
		return
	}
	w.WriteHeader(http.StatusNoContent)
}

func (h *ModerationHandler) Publish(w http.ResponseWriter, r *http.Request) {
	id, err := pathID(r)
	if err != nil {
		responseError(w, http.StatusBadRequest, "invalid article id")
		return
	}
	if err := h.service.Publish(r.Context(), id); err != nil {
		moderationError(w, err)
		return
	}
	w.WriteHeader(http.StatusNoContent)
}

func (h *ModerationHandler) Reject(w http.ResponseWriter, r *http.Request) {
	id, err := pathID(r)
	if err != nil {
		responseError(w, http.StatusBadRequest, "invalid article id")
		return
	}
	if err := h.service.Reject(r.Context(), id); err != nil {
		moderationError(w, err)
		return
	}
	w.WriteHeader(http.StatusNoContent)
}
