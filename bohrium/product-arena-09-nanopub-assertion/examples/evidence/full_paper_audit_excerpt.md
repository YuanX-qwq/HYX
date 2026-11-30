# Assertion audit — Deep Residual Learning for Image Recognition

2015 · DOI `-` · arXiv `1512.03385` · sha256 `1e0651b6810ecba3`

148 assertions, 0 conflict group(s), 0 unsupported sentence(s).

| # | assertion | relation | page | evidence | conf | checks |
| - | - | - | - | - | - | - |
| 1 | Deeper neural networks are more difficult to train. | `hasProperty` | p.1 | `Deeper neural networks are more difficult to train.` | 0.95 | - |
| 2 | An ensemble of these residual nets achieves 3.57% error on the ImageNet test set. | `achieves` | p.1 | `An ensemble of these residual nets achieves 3.57% error on the` | 0.95 | - |
| 3 | The depth of representations is of central importance for many visual recognition tasks. | `hasProperty` | p.1 | `The depth of representations is of central importance for` | 0.95 | - |
| 4 | Deep residual nets are foundations of our submissions to ILSVRC & COCO 2015 competitions1, where we  | `hasProperty` | p.1 | `Deep residual nets are foundations of our submissions to ILSVRC & COCO` | 0.95 | NP-NUM-UNIT |
| 5 | Deep convolutional neural networks [22, 21] have led to a series of breakthroughs for image classifi | `hasProperty` | p.1 | `Deep convolutional neural networks [22, 21] have led to a series of` | 0.95 | - |
| 6 | Deep networks naturally integrate low/mid/highlevel features [50] and classifiers in an end-to-end m | `relatedTo` | p.1 | `Deep networks naturally integrate low/mid/highlevel features [50] and` | 0.85 | NP-NO-VERB |
| 7 | The deeper network has higher training error | `hasProperty` | p.1 | `deeper network has higher training error` | 0.95 | - |
| 8 | Similar phenomena on ImageNet is presented in Fig. 4. greatly benefited from very deep models. | `hasProperty` | p.1 | `Similar phenomena on ImageNet is presented in Fig. 4.` | 0.95 | - |
| 9 | Driven by the significance of depth, a question arises: Is learning better networks as easy as stack | `hasProperty` | p.1 | `a question arises: Is learning better` | 0.95 | - |
| 10 | An obstacle to answering this question was the notorious problem of vanishing/exploding gradients [1 | `hasProperty` | p.1 | `An obstacle to answering this question was the notorious problem of va` | 0.95 | - |
| 11 | When deeper networks are able to start converging, a degradation problem has been exposed: with the  | `hasProperty` | p.1 | `converging, a degradation problem has been exposed: with the network d` | 0.95 | NP-HEDGED |
| 12 | Unexpectedly, such degradation is not caused by overfitting, and adding more layers to a suitably de | `hasProperty` | p.1 | `Unexpectedly, such degradation is not caused by overfitting, and addin` | 0.95 | NP-NEGATED |
| 13 | The degradation (of training accuracy) indicates | `reports` | p.1 | `degradation (of training accuracy)` | 0.61 | NP-EVIDENCE-INSUFFICIENT, NP-HEDGED |
| 14 | There exists a solution by construction to the deeper model: the added layers are identity mapping | `hasProperty` | p.1 | `There exists a solution by construction to the deeper model: the added` | 0.61 | NP-EVIDENCE-INSUFFICIENT |
| 15 | The existence of this constructed solution indicates that a deeper model should produce no higher tr | `reports` | p.1 | `The existence of this constructed solution indicates that a deeper mod` | 0.95 | NP-HEDGED, NP-NEGATED |
| 16 | Residual learning: a building block. are comparably good or better than the constructed solution (or | `hasProperty` | p.2 | `Residual learning: a building block. are comparably good or better` | 0.95 | - |
| 17 | The original mapping is recast into F(x)+x. | `hasProperty` | p.2 | `original mapping is recast` | 0.95 | - |
| 18 | To the extreme, if an identity mapping were optimal, it would be easier to push the residual to zero | `hasProperty` | p.2 | `extreme, if an identity mapping were optimal, it would` | 0.95 | - |
