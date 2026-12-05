#(define (key-color number)
   (let ((color (assv number key-colors)))
     (if color (map (lambda (value) (/ value 255.0)) (cdr color)) black)))

#(define (key-number head)
   (let ((pitch (ly:event-property (event-cause head) 'pitch)))
     (and (ly:pitch? pitch) (* 2 (ly:pitch-tones pitch)))))

#(define (color-notehead head)
   (let ((key (key-number head)))
     (if (integer? key) (key-color (modulo key 12)) black)))

% The badge is a separate item so half and whole notes keep their open heads.
#(define (center-stencil stencil)
   (ly:stencil-aligned-to (ly:stencil-aligned-to stencil X CENTER) Y CENTER))

#(define (print-badge grob)
   (ly:stencil-add
    (center-stencil (grob-interpret-markup grob
      #{ \markup \with-color #(key-color 0) \draw-circle #0.78 #0 ##t #}))
    (center-stencil (grob-interpret-markup grob
      #{ \markup \with-color #white \fontsize #-4 \bold "C" #}))))

#(define (badge-x-offset badge)
   (let* ((head (ly:grob-parent badge X))
          (extent (ly:grob-extent head head X)))
     (/ (+ (car extent) (cdr extent)) 2)))

#(define middle-c-badge
   (make-engraver
    (acknowledgers
     ((note-head-interface engraver head source)
      (when (and mark-middle-c? (equal? (key-number head) 0))
        (let ((badge (ly:engraver-make-grob engraver 'TextScript (event-cause head))))
          (ly:grob-set-property! badge 'stencil print-badge)
          (ly:grob-set-property! badge 'direction
            (if (< (ly:grob-property head 'staff-position 0) 0) DOWN UP))
          (ly:grob-set-property! badge 'staff-padding 0.15)
          (ly:grob-set-property! badge 'X-offset badge-x-offset)
          (ly:grob-set-parent! badge X head)
          (ly:side-position-interface::set-axis! badge Y)
          (ly:pointer-group-interface::add-grob badge 'side-support-elements head)))))))

#(set-default-paper-size notation-paper-size)
#(define normal-staff-size 30)
% Keep the paper's text size for the title and set the music size in the layout.
#(set-global-staff-size normal-staff-size)

\paper {
  top-margin = 13\mm
  bottom-margin = 13\mm
  left-margin = 15\mm
  right-margin = 15\mm
  short-indent = 15\mm
  ragged-last-bottom = ##t
  markup-system-spacing.padding = #3.5
  system-system-spacing.basic-distance = #(if song-has-lyrics? 15 12)
  system-system-spacing.padding = #(if song-has-lyrics? 3.5 1)
  bookTitleMarkup = \markup \override #'(baseline-skip . 3.5) \column {
    \fill-line { \fromproperty #'header:dedication }
    \fill-line { \huge \larger \larger \bold \fromproperty #'header:title }
    \fill-line { \large \bold \fromproperty #'header:subtitle }
    \fill-line { \smaller \bold \fromproperty #'header:subsubtitle }
    \fill-line { \fromproperty #'header:poet \bold \fromproperty #'header:instrument }
    \fill-line { \null \fromproperty #'header:composer }
    \fill-line { \fromproperty #'header:meter \fromproperty #'header:arranger }
  }
}

\header {
  tagline = ##f
}

\layout {
  #(layout-set-staff-size (* normal-staff-size notation-scale))
  \context {
    \Score
    \override SpacingSpanner.spacing-increment = #(if (< notation-scale 1) 0.9 1.2)
  }
  \context {
    \Lyrics
    \override VerticalAxisGroup.nonstaff-unrelatedstaff-spacing.padding = #3.3
  }
  \context {
    \Voice
    \consists #middle-c-badge
    \override NoteHead.color = #color-notehead
  }
}
